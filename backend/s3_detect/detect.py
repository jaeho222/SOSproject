"""③ 탐지 — 이주호: Carbon · EXAONE 병렬

1. 전체 점검 (Carbon low) 과 한국 특화 점검 (Carbon + 한국 특화 프롬프트, --exaone 이면 EXAONE) 을 병렬로
2. 후보 합치기
3. 작은 디테일이거나 불확실한 후보는 원본에서 잘라 Carbon 으로 재확인 (병렬, ZOOM_EFFORT)

실행 (backend 폴더에서):
  python -m s3_detect.detect s3_detect/tests/fixtures/sample_poster.png
  python -m s3_detect.detect --preprocessed storage/<id>/preprocessed.json   # ② 결과에서
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from shared.schemas.candidates import Candidate, Candidates, Category, PageScene, Source, TextItem

from .clients import exaone, gemini
from .merge import merge
from .zoom import recheck

PROMPTS = Path(__file__).parent / "prompts"
RESIZE_MAX = 1536      # 모델 입력용 축소본 긴 변 (px)
MAX_ZOOM = 6           # 한 쪽에서 확대 재확인할 최대 후보 수
# 확대 재확인 effort. 기본 low, 환경변수 ZOOM_EFFORT=medium|high 로 바꿀 수 있다.
# 합성 포스터 깃발(줄 8개) 기준 low 13s · medium 47s · high 117~179s 로 셋 다 정답.
# 안전한국훈련 경찰 견장(무궁화 자리에 별)을 '별'로 적은 비율: low 6번 중 3번, high 3번 중 1번 — 차이 근거 없음.
# high 는 안전한국 3회 동시 실행에서 확대 1건 67~234초, 18건 중 8건이 240초 타임아웃 → 1회 13분이라 시연에 못 쓴다.
ZOOM_EFFORT = os.getenv("ZOOM_EFFORT", "low")
# EXAONE 4.5 (Q4_K_M, 맥북 llama-server) 은 기본으로 끈다. 합성 포스터 3회 기준
# 한국 특화 63~120초로 Carbon(19~46초)보다 느리고, Carbon 이 못 찾은 요소를 더 찾지 못했으며,
# 같은 설명의 후보를 여러 개 내거나 없는 것을 지어냄("초콜릿 바"). 실제 사례로 다시 비교할 때만 켠다.
USE_EXAONE = os.getenv("USE_EXAONE", "") == "1"

_ITEM = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": [c.value for c in Category]},
        "description": {"type": "string"},
        "text": {"type": "string"},
        "bbox": {"type": "array", "items": {"type": "integer"}},
        "small_detail": {"type": "boolean"},
        "certain": {"type": "boolean"},
        "search_hints": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["category", "description", "small_detail", "certain", "search_hints"],
}
SCHEMA = {
    "type": "object",
    "properties": {
        "scene": {"type": "string"},
        "texts": {"type": "array", "items": {
            "type": "object",
            "properties": {"text": {"type": "string"}, "bbox": {"type": "array", "items": {"type": "integer"}}},
            "required": ["text"]}},
        "candidates": {"type": "array", "items": _ITEM},
    },
    "required": ["scene", "texts", "candidates"],
}

# EXAONE(llama-server)은 스키마를 문법으로 강제한다. 선택 필드로 두면 bbox·text 를 통째로 빼서
# 합치기가 안 되므로 EXAONE 에서는 필수로 건다 (글자 없는 요소는 text "").
_BBOX4 = {"type": "array", "items": {"type": "integer", "minimum": 0, "maximum": 1000}, "minItems": 4, "maxItems": 4}
EXAONE_SCHEMA = {
    **SCHEMA,
    "properties": {
        **SCHEMA["properties"],
        "texts": {"type": "array", "items": {
            "type": "object", "properties": {"text": {"type": "string"}, "bbox": _BBOX4},
            "required": ["text", "bbox"]}},
        "candidates": {"type": "array", "items": {
            **_ITEM, "properties": {**_ITEM["properties"], "bbox": _BBOX4},
            "required": [*_ITEM["required"], "text", "bbox"]}},
    },
}


@dataclass
class DetectPage:
    """② 전처리 결과 중 탐지에 필요한 것. ② 출력에서는 from_preprocessed() 로 만든다."""
    original_path: str
    resized_path: str | None = None   # 없으면 여기서 줄임
    page: int = 0                     # 0부터 (⑤ image_paths 순서와 같음)
    ocr_lines: list[str] = field(default_factory=list)


def from_preprocessed(doc) -> tuple[str, list[DetectPage]]:
    """② PreprocessedDocument (모델 또는 dict) → (document_id, DetectPage 목록).

    ② page_number 는 1부터라서 0부터로 바꾼다. bbox 는 ③ 형식(0~1000)을 쓰므로 ② 픽셀 좌표는 안 쓴다.
    """
    if hasattr(doc, "model_dump"):
        doc = doc.model_dump()
    pages = []
    for p in sorted(doc["pages"], key=lambda x: x["page_number"]):
        ocr = p.get("ocr") or {}
        lines = [b.get("text", "") for b in ocr.get("blocks") or []] or (ocr.get("full_text") or "").splitlines()
        pages.append(DetectPage(original_path=p["original_image"], resized_path=p.get("model_image"),
                                page=p["page_number"] - 1,
                                ocr_lines=list(dict.fromkeys(t.strip() for t in lines if t and t.strip()))))
    return doc["document_id"], pages


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _resized(page: DetectPage, original: Image.Image) -> bytes:
    if page.resized_path:
        return Path(page.resized_path).read_bytes()
    img = original.copy()
    img.thumbnail((RESIZE_MAX, RESIZE_MAX), Image.LANCZOS)
    return _png(img)


def _bbox(v) -> list[int] | None:
    if isinstance(v, list) and len(v) == 4 and all(isinstance(x, (int, float)) for x in v):
        b = [int(min(1000, max(0, x))) for x in v]
        return b if b[2] > b[0] and b[3] > b[1] else None
    return None


def _to_candidates(res: dict, page: int, source: Source) -> list[Candidate]:
    out = []
    for i, it in enumerate(res.get("candidates", [])):
        try:
            cat = Category(it.get("category", "other"))
        except ValueError:
            cat = Category.other
        out.append(Candidate(id=f"{source.value}-{i}", page=page, category=cat,
                             description=it.get("description", "").strip(),
                             text=(it.get("text") or "").strip() or None, bbox=_bbox(it.get("bbox")),
                             small_detail=bool(it.get("small_detail")), certain=bool(it.get("certain")),
                             search_hints=[h for h in it.get("search_hints", []) if h], sources=[source]))
    return out


# EXAONE 은 bbox 를 [ymin, xmin, ...] 으로 달라고 해도 [xmin, ymin, ...] 으로 준다 (합성 포스터 실측).
# 그래서 EXAONE 에는 x 먼저로 요청하고 받은 뒤 ③ 형식(y 먼저)으로 바꾼다.
_YX_RULE = "bbox 는 [ymin, xmin, ymax, xmax], 0~1000 정수."
_XY_RULE = "bbox 는 [xmin, ymin, xmax, ymax], 0~1000 정수."


def _xy_to_yx(res: dict) -> dict:
    for it in [*res.get("candidates", []), *res.get("texts", [])]:
        b = it.get("bbox")
        if isinstance(b, list) and len(b) == 4:
            it["bbox"] = [b[1], b[0], b[3], b[2]]
    return res


def _korea_path(png: bytes, use_exaone: bool) -> tuple[dict, dict, Source]:
    prompt = (PROMPTS / "detect_korea.md").read_text(encoding="utf-8")
    if use_exaone:
        assert _YX_RULE in prompt, "detect_korea.md 의 bbox 규칙 문장이 바뀜 — _YX_RULE 도 맞출 것"
        res, meta = exaone.generate_json(prompt.replace(_YX_RULE, _XY_RULE), [png], EXAONE_SCHEMA)
        return _xy_to_yx(res), meta, Source.exaone
    res, meta = gemini.generate_json(prompt, [png], SCHEMA, effort="low")
    return res, meta, Source.carbon_korea


def detect_page(page: DetectPage, use_exaone: bool | None = None, korea: bool = True,
                zoom: bool = True, zoom_effort: str = ZOOM_EFFORT,
                log=print, progress=None) -> tuple[PageScene, list[Candidate], list[dict]]:
    """progress(step, status, page=, **info): 화면 진행 표시용. 실패해도 탐지는 계속한다.
      step   = "general"(전체 점검) | "korea"(한국 특화) | "zoom"(확대 재확인)
      status = "running" | "done" | "error"
      info   = count(후보 수, general·korea done) · n(확대 대상 수, zoom)
    """
    def tell(step: str, status: str, **info) -> None:
        if progress is None:
            return
        try:
            progress(step, status, page=page.page, **info)
        except Exception:
            pass

    def tell_when_done(step: str):
        # 두 경로 중 먼저 끝난 쪽을 바로 알리려고 future 완료 시점에 부른다 (result() 순서와 무관)
        def cb(f):
            if f.exception() is not None:
                tell(step, "error")
            else:
                tell(step, "done", count=len(f.result()[0].get("candidates", [])))
        return cb

    original = Image.open(page.original_path).convert("RGB")
    png = _resized(page, original)
    if use_exaone is None:   # 기본은 Carbon 한국 특화. EXAONE 은 USE_EXAONE=1 일 때만 (아래 USE_EXAONE 설명)
        use_exaone = korea and USE_EXAONE and exaone.available()
    trace = []

    general_prompt = (PROMPTS / "detect_general.md").read_text(encoding="utf-8")
    with ThreadPoolExecutor(max_workers=2) as pool:
        tell("general", "running")
        f_gen = pool.submit(gemini.generate_json, general_prompt, [png], SCHEMA, "low")
        f_gen.add_done_callback(tell_when_done("general"))
        f_kor = None
        if korea:
            tell("korea", "running")
            f_kor = pool.submit(_korea_path, png, use_exaone)
            f_kor.add_done_callback(tell_when_done("korea"))
        groups, errors = [], []
        gen_res: dict = {}
        try:
            gen_res, gen_meta = f_gen.result()
            trace.append({"step": "general", **gen_meta})
            log(f"  전체 점검: 후보 {len(gen_res.get('candidates', []))}개 ({gen_meta['elapsed']}s)")
            groups.append(_to_candidates(gen_res, page.page, Source.carbon))
        except Exception as e:  # 한 경로가 죽어도 다른 경로 결과는 살린다
            errors.append(f"전체 점검: {e}")
            trace.append({"step": "general", "error": str(e)})
            log(f"  전체 점검 실패: {e}")
        kor_res: dict = {}
        if f_kor:
            try:
                kor_res, kor_meta, src = f_kor.result()
                trace.append({"step": f"korea:{src.value}", **kor_meta})
                log(f"  한국 특화({src.value}): 후보 {len(kor_res.get('candidates', []))}개 ({kor_meta['elapsed']}s)")
                groups.append(_to_candidates(kor_res, page.page, src))
            except Exception as e:
                errors.append(f"한국 특화: {e}")
                trace.append({"step": "korea", "error": str(e)})
                log(f"  한국 특화 실패: {e}")
    if not groups:
        # 이 쪽을 아무도 못 봤는데 후보 0개로 넘기면 ⑤가 '특이 위험 미발견'으로 끝낼 수 있다 → 실패로 올린다
        raise DetectError(f"{page.page}쪽 탐지 실패 — " + " / ".join(errors))
    base = gen_res or kor_res      # scene·texts 는 전체 점검 것을 쓰고, 없으면 한국 특화 것

    merged = merge(groups)
    for i, c in enumerate(merged, 1):
        c.id = f"p{page.page}-c{i}"

    if zoom:
        # 글자는 OCR·전체 점검이 이미 읽으므로 확대하지 않는다 (모양이 뜻을 바꾸는 요소만)
        targets = [c for c in merged if c.bbox and c.category != Category.text
                   and (c.small_detail or not c.certain)][:MAX_ZOOM]
        if targets:
            tell("zoom", "running", n=len(targets))
            with ThreadPoolExecutor(max_workers=len(targets)) as pool:
                futs = {c.id: pool.submit(recheck, c, original, png, zoom_effort) for c in targets}
            for i, c in enumerate(merged):
                if c.id in futs:
                    try:
                        merged[i], meta = futs[c.id].result()
                        trace.append({"step": f"zoom:{c.id}", **meta})
                    except Exception as e:
                        trace.append({"step": f"zoom:{c.id}", "error": str(e)})
            log(f"  확대 재확인: {len(targets)}개")
            tell("zoom", "done", n=len(targets))

    scene = PageScene(page=page.page, scene=base.get("scene", ""),
                      texts=[TextItem(text=t["text"], bbox=_bbox(t.get("bbox")))
                             for t in base.get("texts", []) if t.get("text")])
    return scene, merged, trace


class DetectError(RuntimeError):
    """한 쪽에서 모든 탐지 경로가 실패함. 파이프라인은 이 자료를 '추가 검토 필요'로 보낸다."""


def detect(pages: list[DetectPage], request_id: str = "local", **kw) -> tuple[Candidates, list[dict]]:
    """여러 쪽 탐지. 한 쪽이라도 DetectError 면 전체를 실패로 올린다 (일부 쪽만 넘기면 빠진 쪽이 '미발견'이 됨)."""
    scenes, cands, trace, ocr = [], [], [], []
    for p in pages:
        s, c, t = detect_page(p, **kw)
        scenes.append(s)
        cands += c
        trace += t
        ocr += p.ocr_lines
        ocr += [t.text for t in s.texts]
    return Candidates(request_id=request_id, pages=scenes, candidates=cands,
                      ocr_texts=_dedupe_texts(ocr)), trace


def _dedupe_texts(lines: list[str]) -> list[str]:
    """② OCR 줄 먼저, 그다음 모델이 읽은 글자. 공백·기호만 다른 같은 글자는 하나만."""
    seen, out = set(), []
    for t in lines:
        k = re.sub(r"[\s\W_]+", "", t or "")
        if k and k not in seen:
            seen.add(k)
            out.append(t.strip())
    return out


def detect_document(doc, **kw) -> tuple[Candidates, list[dict]]:
    """파이프라인 진입점: ② PreprocessedDocument → ③ Candidates."""
    doc_id, pages = from_preprocessed(doc)
    return detect(pages, request_id=doc_id, **kw)


def main(argv=None):
    ap = argparse.ArgumentParser(description="③ 탐지 단독 실행")
    ap.add_argument("images", nargs="*", help="이미지 경로 (또는 --preprocessed)")
    ap.add_argument("--preprocessed", help="② 전처리 결과 JSON (PreprocessedDocument)")
    ap.add_argument("--no-korea", action="store_true", help="한국 특화 경로 끄기")
    ap.add_argument("--exaone", action="store_true", help="한국 특화를 EXAONE 으로 (기본은 Carbon)")
    ap.add_argument("--no-zoom", action="store_true", help="확대 재확인 끄기")
    ap.add_argument("--zoom-effort", default=ZOOM_EFFORT, choices=["low", "medium", "high"])
    ap.add_argument("--out", help="결과 JSON 저장 경로")
    a = ap.parse_args(argv)
    t0 = time.time()
    if a.preprocessed:
        doc_id, pages = from_preprocessed(json.loads(Path(a.preprocessed).read_text(encoding="utf-8")))
    elif a.images:
        doc_id, pages = "local", [DetectPage(original_path=p, page=i) for i, p in enumerate(a.images)]
    else:
        ap.error("이미지 경로나 --preprocessed 중 하나는 필요")
    log = lambda *x: print(*x, file=sys.stderr)
    cands, trace = detect(pages, request_id=doc_id, korea=not a.no_korea, zoom=not a.no_zoom,
                          use_exaone=True if a.exaone else None,
                          zoom_effort=a.zoom_effort, log=log)
    out = {"candidates": json.loads(cands.model_dump_json()), "trace": trace,
           "total_elapsed": round(time.time() - t0, 1)}
    text = json.dumps(out, ensure_ascii=False, indent=2)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        log(f"저장: {a.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
