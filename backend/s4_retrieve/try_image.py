"""이미지/PDF 한 장으로 ② 전처리·OCR → ④ 검색까지 돌려 보기 (③ 탐지 없이).

backend 폴더에서:
    python -m s4_retrieve.try_image 포스터.png
    python -m s4_retrieve.try_image 포스터.png --text "문구" --date 2026-05-17 --country KR
    python -m s4_retrieve.try_image --ocr-json ../storage/doc_xxx/ocr_result.json   # 이미 OCR 해 둔 결과 재사용
"""
import argparse
import json
from pathlib import Path

from .retrieve import ocr_texts_from, repo_path, retrieve


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", nargs="?", help="PNG/JPG/PDF/WEBP/HEIC")
    ap.add_argument("--ocr-json", help="run_document_ocr 가 저장한 ocr_result.json")
    ap.add_argument("--text", default="", help="마케팅 문구")
    ap.add_argument("--date", default="", help="게시일 YYYY-MM-DD")
    ap.add_argument("--country", default="KR")
    a = ap.parse_args()

    if a.ocr_json:
        doc = json.loads(Path(a.ocr_json).read_text(encoding="utf-8"))
    elif a.file:
        from s2_preprocess import preprocess, run_document_ocr
        doc = run_document_ocr(preprocess(a.file, output_root=str(repo_path("storage"))))
    else:
        ap.error("이미지 파일 또는 --ocr-json 이 필요하다")

    ocr = ocr_texts_from(doc)
    print("[OCR]", ocr)
    out = retrieve({"text": a.text, "ocr_texts": ocr, "post_date": a.date, "target_country": a.country})
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
