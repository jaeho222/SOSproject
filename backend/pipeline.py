"""②~⑤ 순서대로 묶기

    ① 업로드 파일 → ② 전처리(PNG·축소본) → ③ 탐지 → ④ 검색 → ⑤ 판결

- ② OCR(PaddleOCR)은 ③ 탐지와 동시에 돌린다. ③ 은 이미지만 보고, OCR 줄은 끝난 뒤 후보의 ocr_texts 에 합친다.
- 단계가 실패해도 예외를 밖으로 던지지 않는다. ③ 이 실패하면 후보 없이 ⑤ 로 넘겨 '추가 검토 필요'가 나온다.
  (② 전처리 실패만 예외 — 파일 자체를 못 읽은 경우)

사용법 (저장소 루트에서):
    python backend/pipeline.py 이미지.png [--date 2026-08-15] [--text "문구"] [--no-ocr] [--out 결과.json]
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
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


def _ocr(doc: dict) -> list[str]:
    """OCR 줄 목록. doc["pages"][i]["ocr"] 도 채운다."""
    run_document_ocr(doc)
    return ocr_texts_from(doc)


def run(file_path: str | Path | None = None, *, preprocessed: Optional[dict] = None,
        text: Optional[str] = None, post_date: Optional[str] = None, channel: Optional[str] = None,
        target_country: str = "KR", ocr: bool = True, detect_kw: Optional[dict] = None,
        judge_client: Any = None, log_fn: Callable[..., None] = print) -> dict:
    """파일 하나를 끝까지 검사한다. preprocessed 를 주면 ② 전처리를 건너뛴다.

    반환: {document_id, preprocessed, candidates, trace, evidence, verdict, timings, warnings}
    """
    timings: dict[str, float] = {}
    warnings: list[str] = []
    t_all = time.time()

    # ② 전처리
    t = time.time()
    doc = preprocessed if preprocessed is not None else preprocess(file_path)
    timings["preprocess"] = round(time.time() - t, 1)
    doc_id = doc["document_id"]
    log_fn(f"[②] {doc_id}: {len(doc['pages'])}쪽 ({timings['preprocess']}s)")

    # ② OCR ∥ ③ 탐지
    cands_dict: Optional[dict] = None
    trace: list[dict] = []
    ocr_lines: list[str] = []
    t = time.time()
    with ThreadPoolExecutor(max_workers=1) as pool:
        f_ocr = pool.submit(_ocr, doc) if ocr else None
        try:
            cands, trace = detect_document(doc, log=log_fn, **(detect_kw or {}))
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

    if cands_dict is not None and ocr_lines:
        cands_dict["ocr_texts"] = _dedupe_texts([*ocr_lines, *cands_dict.get("ocr_texts", [])])

    # ④ 검색 (실패해도 예외 없이 warnings 로 돌아온다)
    t = time.time()
    payload = {
        "ocr_texts": (cands_dict or {}).get("ocr_texts") or ocr_lines,
        "candidates": (cands_dict or {}).get("candidates", []),
        "text": text, "date": post_date, "country": target_country,
    }
    evidence = retrieve(payload)
    timings["retrieve"] = round(time.time() - t, 1)
    warnings += [f"④ {w}" for w in evidence.get("warnings", [])]
    log_fn(f"[④] 근거 {len(evidence.get('evidence', []))}건 ({timings['retrieve']}s)")

    # ⑤ 판결 (실패해도 예외 없이 '추가 검토 필요' Verdict)
    t = time.time()
    pages = sorted(doc["pages"], key=lambda x: x["page_number"])
    meta = JudgeMeta(upload_id=doc_id, text=text, post_date=post_date, channel=channel,
                     target_country=target_country, image_paths=[p["model_image"] for p in pages])
    verdict = json.loads(judge(meta, cands_dict, evidence, client=judge_client).model_dump_json())
    timings["judge"] = round(time.time() - t, 1)
    timings["total"] = round(time.time() - t_all, 1)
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
