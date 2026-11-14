"""맥락 항목 + 공개 데이터셋 → bge-m3 임베딩 → 인덱스

backend 폴더에서:
    python -m s4_retrieve.context_db.build_index --device cuda     # GPU 없으면 --device 빼기 (CPU 약 1시간)

읽는 파일
    backend/s4_retrieve/context_db/entries/*.json   사례 카드, 표현 사전 (git 에 올림)
    storage/datasets/*                              KOLD, UnSmile, KoSBi 원본 (git 제외)
결과
    storage/rag_index/  (.env 의 RAG_INDEX, git 제외)
상대 경로는 저장소 루트 기준이라 어느 폴더에서 실행해도 같다.
"""
import argparse
import glob
from pathlib import Path

from ..rag.retriever import build_index
from ..retrieve import index_dir, repo_path

HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", default="storage/datasets")
    ap.add_argument("--out", default=None, help="기본: RAG_INDEX (storage/rag_index)")
    ap.add_argument("--device", default=None, help="cuda / cpu (기본: 자동)")
    ap.add_argument("--backend", choices=["st", "tfidf"], default="st")
    ap.add_argument("--max-per-cat", type=int, default=3000)
    a = ap.parse_args()
    out = repo_path(a.out) if a.out else index_dir()
    ds = repo_path(a.datasets)
    files = sorted(glob.glob(str(HERE / "entries" / "*.json"))) + \
        sorted(str(p) for p in ds.glob("*") if p.is_file() and p.name != ".gitkeep")
    if not any(ds.glob("*")):
        print(f"주의: {ds} 에 데이터셋이 없다. 사례·사전만으로 빌드한다.")
    print(f"인덱스 생성 → {out}")
    build_index(files, str(out), backend=a.backend, max_per_cat=a.max_per_cat,
                min_lex_freq=10**9,   # 자동 추출 표현은 쓰지 않는다 (사전은 entries/ 에서 직접 관리)
                device=a.device)
    print("완료")


if __name__ == "__main__":
    main()
