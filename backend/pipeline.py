"""②~⑤ 순서대로 묶기

    ① 업로드 파일 → ② 전처리(PNG·축소본) → ③ 탐지 → ④ 검색 → ⑤ 판결

- ② OCR(PaddleOCR)은 ③ 탐지와 동시에 돌린다. ③ 은 이미지만 보고, OCR 줄은 끝난 뒤 후보의 ocr_texts 에 합친다.
- 단계가 실패해도 예외를 밖으로 던지지 않는다. ③ 이 실패하면 후보 없이 ⑤ 로 넘겨 '추가 검토 필요'가 나온다.
  (② 전처리 실패만 예외 — 파일 자체를 못 읽은 경우)
- ③ 경로 일부 실패, ④ 검색 실패처럼 '보지 못한 부분'이 있으면 '특이 위험 미발견'으로 끝내지 않고
  '추가 검토 필요'로 바꾸고 이유를 verdict.notes 에 남긴다 (⑥ 결재 스냅샷에도 남도록).

사용법 (저장소 루트에서):
    python backend/pipeline.py 이미지.png [--date 2026-08-15] [--text "문구"] [--no-ocr] [--out 결과.json]
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Optional

BACKEND = Path(__file__).resolve().parent
for p in (str(BACKEND), str(BACKEND.parent)):   # ③~⑤ 는 backend 기준, ①·② 는 저장소 루트 기준으로 import
    if p not in sys.path:
        sys.path.insert(0, p)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(BACKEND.parent / ".env")

from s2_preprocess import preprocess, run_document_ocr  # noqa: E402
from s3_detect.detect import DetectError, _dedupe_texts, detect_document  # noqa: E402
from s4_retrieve.retrieve import ocr_texts_from, retrieve  # noqa: E402
from s5_judge.judge import JudgeMeta, judge  # noqa: E402

log = logging.getLogger("pipeline")

# ④ 검색기는 전역 캐시를 쓰고 Supabase 변경을 반영할 때 문서 목록을 바꾼다. /analyze 동시 요청이 겹치면
# 목록이 꼬일 수 있어서 검색은 한 번에 하나씩 (데워진 뒤 1회 약 4초)
_RETRIEVE_LOCK = threading.Lock()

# ④ warnings 중 '검색을 못 했다'는 뜻인 것. Supabase 반영 실패는 로컬 항목으로 검색은 했으므로 제외
_RETRIEVE_FAILED = ("검색 인덱스 로드 실패", "검색 중 오류")
NO_RISK = "특이 위험 미발견"


def _detect_path_errors(trace: list[dict]) -> list[str]:
    """③ 전체 점검·한국 특화 중 실패한 경로 (확대 재확인 실패는 앞 묘사가 남으므로 제외)."""
    return [f"③ {t['step']} 경로 실패: {t['error']}" for t in trace
            if t.get("error") and not str(t.get("step", "")).startswith("zoom")]


def _guard_verdict(verdict: dict, gaps: list[str]) -> None:
    """보지 못한 부분이 있는데 '특이 위험 미발견'이면 '추가 검토 필요'로 바꾼다. 이유는 notes 에 남긴다."""
    if not gaps:
        return
    verdict.setdefault("notes", []).extend(gaps)
    if verdict.get("overall") == NO_RISK:
        verdict["overall"] = "추가 검토 필요"
        verdict["approver_summary"] = ("일부 단계가 실패해 확인하지 못한 부분이 있어 자동으로 '미발견'을 확정하지 않았습니다. "
                                       "게시 전 담당자가 직접 검토해 주세요. (원래 요약: "
                                       f"{verdict.get('approver_summary', '')})")


def _ocr(doc: dict) -> list[str]:
    """OCR 줄 목록. doc["pages"][i]["ocr"] 도 채운다."""
    run_document_ocr(doc)
    return ocr_texts_from(doc)


class _DetectProgress:
    """③ 탐지 안쪽 진행(OCR ∥ 전체 점검 ∥ 한국 특화 → 확대 재확인)을 화면 한 줄 문구로 만든다.
    여러 스레드에서 불리므로 잠금을 건다. 문구는 진행 목록 오른쪽 칸(약 15자)에 들어가게 짧게."""
    LABEL = {"ocr": "글자 읽기", "general": "전체 점검", "korea": "한국 맥락 점검"}
    SHORT = {"ocr": "글자", "general": "전체", "korea": "한국 맥락"}

    def __init__(self, n_pages: int, emit: Callable[[str], None]):
        self.n_pages, self.emit = n_pages, emit
        self.running: dict[str, None] = {}   # 시작 순서를 지키는 집합
        self.page: Optional[int] = None
        self.zoom: Optional[int] = None
        self.lock = threading.Lock()

    def update(self, step: str, status: str, page: Optional[int] = None, n: Optional[int] = None, **_) -> None:
        with self.lock:
            if page is not None:
                self.page = page
            if step == "zoom":
                self.zoom = n if status == "running" else None
            elif status == "running":
                self.running[step] = None
            else:
                self.running.pop(step, None)
            text = self._text()
        self.emit(text)

    def _text(self) -> str:
        if self.zoom:
            body = f"확대 재확인 {self.zoom}개 중"
        elif len(self.running) > 1:
            body = "·".join(self.SHORT[k] for k in self.running) + " 점검 중"
        elif self.running:
            body = self.LABEL[next(iter(self.running))] + " 중"
        else:
            body = "후보 정리 중"
        if self.n_pages > 1 and self.page is not None:
            return f"{self.page + 1}/{self.n_pages}쪽 · {body}"
        return body


def run(file_path: str | Path | None = None, *, preprocessed: Optional[dict] = None,
        text: Optional[str] = None, post_date: Optional[str] = None, channel: Optional[str] = None,
        target_country: str = "KR", ocr: bool = True, detect_kw: Optional[dict] = None,
        judge_client: Any = None, log_fn: Callable[..., None] = print,
        progress: Optional[Callable[..., None]] = None) -> dict:
    """파일 하나를 끝까지 검사한다. preprocessed 를 주면 ② 전처리를 건너뛴다.

    progress(stage, status, **info): 단계가 시작·끝날 때 불린다 (화면 진행 표시용).
      stage  = "preprocess" | "detect" | "retrieve" | "judge"
      status = "running" | "done" | "warn"(실패했지만 다음 단계로 진행)
      info   = seconds, detail

    반환: {document_id, preprocessed, candidates, trace, evidence, verdict, timings, warnings}
    """
    timings: dict[str, float] = {}
    warnings: list[str] = []
    t_all = time.time()

    def report(stage: str, status: str, **info) -> None:
        if progress is None:
            return
        try:
            progress(stage, status, **info)
        except Exception:   # 진행 표시가 실패해도 검사는 계속한다
            log.exception("progress 콜백 오류")

    # ② 전처리
    t = time.time()
    if preprocessed is None:
        report("preprocess", "running")
    doc = preprocessed if preprocessed is not None else preprocess(file_path)
    timings["preprocess"] = round(time.time() - t, 1)
    if preprocessed is None:
        report("preprocess", "done", seconds=timings["preprocess"], detail=f"{len(doc['pages'])}쪽")
    doc_id = doc["document_id"]
    log_fn(f"[②] {doc_id}: {len(doc['pages'])}쪽 ({timings['preprocess']}s)")

    # ② OCR ∥ ③ 탐지
    cands_dict: Optional[dict] = None
    trace: list[dict] = []
    ocr_lines: list[str] = []
    t = time.time()
    report("detect", "running")
    sub = _DetectProgress(len(doc["pages"]), lambda d: report("detect", "running", detail=d))
    with ThreadPoolExecutor(max_workers=1) as pool:
        f_ocr = None
        if ocr:
            sub.update("ocr", "running")
            f_ocr = pool.submit(_ocr, doc)
            f_ocr.add_done_callback(lambda f: sub.update("ocr", "error" if f.exception() else "done"))
        try:
            cands, trace = detect_document(doc, log=log_fn, progress=sub.update, **(detect_kw or {}))
            cands_dict = json.loads(cands.model_dump_json())
            log_fn(f"[③] 후보 {len(cands.candidates)}개 ({round(time.time() - t, 1)}s)")
        except DetectError as e:
            warnings.append(f"③ 탐지 실패: {e}")
            log_fn(f"[③] 실패: {e}")
        except Exception as e:   # 예상 못 한 오류도 '탐지 실패'로 보고 ⑤ 가 추가 검토로 보내게 한다
            log.exception("③ 탐지 중 오류")
            warnings.append(f"③ 탐지 오류: {type(e).__name__}: {e}")
        timings["detect"] = round(time.time() - t, 1)
        if f_ocr:
            try:
                ocr_lines = f_ocr.result()
                log_fn(f"[②] OCR {len(ocr_lines)}줄")
            except Exception as e:
                warnings.append(f"② OCR 실패, 모델이 읽은 글자로 진행: {type(e).__name__}: {e}")
                log_fn(f"[②] OCR 실패: {e}")
    timings["ocr+detect"] = round(time.time() - t, 1)
    gaps = _detect_path_errors(trace)
    warnings += gaps
    if cands_dict is None:
        report("detect", "warn", seconds=timings["ocr+detect"], detail="탐지 실패 — 추가 검토로 진행")
    else:
        n = len(cands_dict.get("candidates", []))
        report("detect", "warn" if gaps else "done", seconds=timings["ocr+detect"],
               detail=f"후보 {n}개 · 글자 {len(ocr_lines)}줄" + (" (일부 경로 실패)" if gaps else ""))

    if cands_dict is not None and ocr_lines:
        cands_dict["ocr_texts"] = _dedupe_texts([*ocr_lines, *cands_dict.get("ocr_texts", [])])

    # ④ 검색 (실패해도 예외 없이 warnings 로 돌아온다)
    t = time.time()
    report("retrieve", "running")
    payload = {
        "ocr_texts": (cands_dict or {}).get("ocr_texts") or ocr_lines,
        "candidates": (cands_dict or {}).get("candidates", []),
        "text": text, "date": post_date, "country": target_country,
    }
    with _RETRIEVE_LOCK:
        evidence = retrieve(payload)
    timings["retrieve"] = round(time.time() - t, 1)
    r_warn = [f"④ {w}" for w in evidence.get("warnings", [])]
    warnings += r_warn
    r_failed = [w for w in r_warn if any(k in w for k in _RETRIEVE_FAILED)]
    gaps += r_failed
    log_fn(f"[④] 근거 {len(evidence.get('evidence', []))}건 ({timings['retrieve']}s)")
    report("retrieve", "warn" if r_failed else "done", seconds=timings["retrieve"],
           detail="검색 실패 — 추가 검토로 진행" if r_failed else f"근거 {len(evidence.get('evidence', []))}건")

    # ⑤ 판결 (실패해도 예외 없이 '추가 검토 필요' Verdict)
    t = time.time()
    report("judge", "running")
    pages = sorted(doc["pages"], key=lambda x: x["page_number"])
    meta = JudgeMeta(upload_id=doc_id, text=text, post_date=post_date, channel=channel,
                     target_country=target_country, image_paths=[p["model_image"] for p in pages])
    verdict = json.loads(judge(meta, cands_dict, evidence, client=judge_client).model_dump_json())
    _guard_verdict(verdict, gaps)
    timings["judge"] = round(time.time() - t, 1)
    timings["total"] = round(time.time() - t_all, 1)
    report("judge", "done", seconds=timings["judge"],
           detail=f"{verdict['overall']} · 지적 {len(verdict['findings'])}건")
    log_fn(f"[⑤] {verdict['overall']} · 지적 {len(verdict['findings'])}건 ({timings['judge']}s) "
           f"· 전체 {timings['total']}s")

    return {"document_id": doc_id, "preprocessed": doc, "candidates": cands_dict, "trace": trace,
            "evidence": evidence, "verdict": verdict, "timings": timings, "warnings": warnings}


def main(argv=None):
    ap = argparse.ArgumentParser(description="②~⑤ 끝까지 실행")
    ap.add_argument("file", help="PDF 또는 이미지")
    ap.add_argument("--text", help="(선택) 마케팅 문구")
    ap.add_argument("--date", help="(선택) 게시일 YYYY-MM-DD")
    ap.add_argument("--channel", help="(선택) 채널")
    ap.add_argument("--country", default="KR")
    ap.add_argument("--no-ocr", action="store_true", help="PaddleOCR 끄기")
    ap.add_argument("--no-zoom", action="store_true", help="③ 확대 재확인 끄기")
    ap.add_argument("--out", help="결과 JSON 저장 경로")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)
    err = lambda *x: print(*x, file=sys.stderr, flush=True)
    res = run(a.file, text=a.text, post_date=a.date, channel=a.channel, target_country=a.country,
              ocr=not a.no_ocr, detect_kw={"zoom": not a.no_zoom}, log_fn=err)
    out = json.dumps(res, ensure_ascii=False, indent=2)
    if a.out:
        Path(a.out).write_text(out, encoding="utf-8")
        err(f"저장: {a.out}")
    else:
        print(out)


if __name__ == "__main__":
    main()
