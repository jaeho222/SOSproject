"""명령줄 도구.

  python -m rag.cli inspect data/kold_v1.json          # 형식 감지·필드 확인
  python -m rag.cli build data/*.json --out index/      # 인덱스 생성
  python -m rag.cli query --index index/ --text "문구"  # 검색 테스트
"""
from __future__ import annotations

import argparse
import glob
import json
import sys
from collections import Counter
from pathlib import Path

from .loaders import read_records, detect_format, load_file


def cmd_inspect(a):
    for p in _expand(a.files):
        recs = read_records(p)
        fmt = a.format or detect_format(recs)
        docs, lex, _ = load_file(p, fmt)
        keys = Counter(k for r in recs[:200] if isinstance(r, dict) for k in r.keys())
        cats = Counter(c for d in docs for c in d.categories)
        print(f"\n=== {p}")
        print(f"레코드 {len(recs):,}개 | 감지 형식: {fmt} | 변환된 문서 {len(docs):,}개 | 표현 후보 {len(lex):,}개")
        print("필드:", ", ".join(f"{k}({v})" for k, v in keys.most_common()))
        print("카테고리 분포:", dict(cats.most_common()))
        if recs:
            print("첫 레코드:", json.dumps(recs[0], ensure_ascii=False)[:500])
        if docs:
            print("변환 예시:", json.dumps(docs[0].to_dict(), ensure_ascii=False)[:500])
        if fmt == "generic" and not docs:
            print("⚠ 형식을 못 알아봤어. --format 으로 지정하거나 필드 이름을 알려줘.")


def cmd_build(a):
    from .retriever import build_index
    files = _expand(a.files)
    if not files:
        sys.exit("입력 파일이 없어.")
    fmts = {}
    for spec in a.format or []:
        name, f = spec.split("=")
        fmts[name] = f
    print(f"인덱스 생성 → {_index(a.out)} (backend={a.backend}, model={a.model})")
    build_index(files, _index(a.out), backend=a.backend, model=a.model, max_per_cat=a.max_per_cat,
                min_lex_freq=a.min_lex_freq, formats=fmts, device=a.device)
    print("완료")


def cmd_query(a):
    from .retriever import Retriever, to_prompt_context
    r = Retriever(_index(a.index)).retrieve(copy_text=a.text or "", ocr_texts=a.ocr or [],
                                    image_description=a.desc or "", suspicions=a.suspect or [],
                                    k_cases=a.k_cases, k_examples=a.k_examples)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print(to_prompt_context(r))


def cmd_run(a):
    import os
    if a.index:
        os.environ["RAG_INDEX"] = _index(a.index)
    from ..retrieve import retrieve   # 기념일(calendar.json)까지 포함한 파이프라인 출력
    payload = json.load(open(a.payload, encoding="utf-8")) if a.payload != "-" else json.load(sys.stdin)
    print(json.dumps(retrieve(payload), ensure_ascii=False, indent=2))


def _index(p):
    """인덱스 경로. 비우면 RAG_INDEX(기본 storage/rag_index), 상대 경로는 저장소 루트 기준."""
    from ..retrieve import index_dir, repo_path
    return str(repo_path(p) if p else index_dir())


def _expand(patterns):
    out = []
    for p in patterns:
        out += sorted(glob.glob(p)) if any(c in p for c in "*?[") else [p]
    return [p for p in out if Path(p).is_file()]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="rag")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("inspect", help="파일 형식·필드 확인")
    p.add_argument("files", nargs="+")
    p.add_argument("--format", choices=["case", "lexicon", "kold", "unsmile", "kmhas", "kosbi", "generic"])
    p.set_defaults(fn=cmd_inspect)

    p = sub.add_parser("build", help="인덱스 생성")
    p.add_argument("files", nargs="+")
    p.add_argument("--out", default=None)
    p.add_argument("--backend", choices=["st", "tfidf"], default="st")
    p.add_argument("--model", default="BAAI/bge-m3")
    p.add_argument("--device", default=None, help="cuda / cpu (기본: 자동)")
    p.add_argument("--max-per-cat", type=int, default=1500, help="출처×카테고리당 최대 예시 수 (0=전부)")
    p.add_argument("--min-lex-freq", type=int, default=3, help="자동 추출 표현의 최소 등장 횟수")
    p.add_argument("--format", action="append", help="파일별 형식 강제: 파일명=형식")
    p.set_defaults(fn=cmd_build)

    p = sub.add_parser("query", help="검색 테스트")
    p.add_argument("--index", default=None)
    p.add_argument("--text", help="마케팅 문구")
    p.add_argument("--ocr", action="append", help="OCR 텍스트 (여러 번 가능)")
    p.add_argument("--desc", help="이미지 설명")
    p.add_argument("--suspect", action="append", help="VLM 1차 의심 요소 (여러 번 가능)")
    p.add_argument("--k-cases", type=int, default=5)
    p.add_argument("--k-examples", type=int, default=10)
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_query)

    p = sub.add_parser("run", help="파이프라인 형식 JSON(ocr_texts/candidates/date/country)으로 검색")
    p.add_argument("payload", help="입력 JSON 파일 경로 (- 이면 stdin)")
    p.add_argument("--index", default=None)
    p.set_defaults(fn=cmd_run)

    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
