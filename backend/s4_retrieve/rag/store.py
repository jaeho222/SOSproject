"""벡터 저장소. 외부 DB 없이 numpy/scipy 행렬 + jsonl 로 저장한다.
수십만 건까지는 이걸로 충분하고, 더 커지면 FAISS 로 바꾸면 된다."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .embed import Embedder


class VectorStore:
    def __init__(self, embedder: Embedder, docs: list[dict], matrix):
        self.embedder = embedder
        self.docs = docs
        self.matrix = matrix
        self._kind = np.array([d["kind"] for d in docs]) if docs else np.array([])

    @classmethod
    def build(cls, embedder: Embedder, docs: list[dict]):
        texts = [d["text"] for d in docs]
        if embedder.name == "tfidf":
            embedder.fit(texts)
        matrix = embedder.encode(texts) if texts else None
        return cls(embedder, docs, matrix)

    def replace_kind(self, kind: str, docs: list[dict]):
        """한 종류(예: 'case')의 문서를 새 목록으로 바꾼다. 인덱스를 다시 빌드하지 않고 해당 문서만 임베딩한다."""
        keep = [i for i, d in enumerate(self.docs) if d["kind"] != kind]
        old = self.matrix[keep] if self.matrix is not None and keep else None
        new = self.embedder.encode([d["text"] for d in docs]) if docs else None
        parts = [m for m in (old, new) if m is not None]
        if parts and hasattr(parts[0], "tocsr"):
            from scipy import sparse
            matrix = sparse.vstack(parts).tocsr()
        else:
            matrix = np.vstack(parts) if parts else None
        self.docs = [self.docs[i] for i in keep] + list(docs)
        self.matrix = matrix
        self._kind = np.array([d["kind"] for d in self.docs]) if self.docs else np.array([])

    def search(self, query: str, k: int = 5, kind: str | None = None, categories: list[str] | None = None):
        if not self.docs or not query.strip():
            return []
        q = self.embedder.encode([query], is_query=True)
        scores = self.matrix @ q.T
        scores = np.asarray(scores.todense() if hasattr(scores, "todense") else scores).ravel()
        mask = np.ones(len(self.docs), dtype=bool)
        if kind:
            mask &= self._kind == kind
        if categories:
            cs = set(categories)
            mask &= np.array([bool(cs & set(d["categories"])) for d in self.docs])
        scores = np.where(mask, scores, -np.inf)
        k = min(k, int(mask.sum()))
        if k <= 0:
            return []
        idx = np.argpartition(-scores, k - 1)[:k]
        idx = idx[np.argsort(-scores[idx])]
        return [{**self.docs[i], "score": float(scores[i])} for i in idx]

    def save(self, d: Path, meta: dict):
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "docs.jsonl", "w", encoding="utf-8") as f:
            for doc in self.docs:
                f.write(json.dumps(doc, ensure_ascii=False) + "\n")
        if self.embedder.name == "tfidf":
            from scipy import sparse
            sparse.save_npz(d / "matrix.npz", self.matrix)
        else:
            np.save(d / "matrix.npy", self.matrix.astype(np.float16))
        self.embedder.save(d)
        (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, d: Path):
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        docs = [json.loads(l) for l in open(d / "docs.jsonl", encoding="utf-8") if l.strip()]
        if meta["backend"] == "tfidf":
            from scipy import sparse
            matrix = sparse.load_npz(d / "matrix.npz")
        else:
            matrix = np.load(d / "matrix.npy").astype(np.float32)
        return cls(Embedder.load(d, meta), docs, matrix), meta
