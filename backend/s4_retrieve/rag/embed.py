"""임베딩 백엔드.

- st    : sentence-transformers (기본 모델 BAAI/bge-m3, 다국어·한국어 성능 좋음, ~2.3GB)
          가벼운 대안: jhgan/ko-sroberta-multitask, intfloat/multilingual-e5-small
- tfidf : 글자 n-gram TF-IDF. 모델 다운로드 없이 바로 돌아감 (오프라인/테스트용)
"""
from __future__ import annotations

import pickle
from pathlib import Path

import numpy as np


class Embedder:
    name = "base"

    def fit(self, texts: list[str]):
        return self

    def encode(self, texts: list[str], is_query: bool = False) -> np.ndarray:
        raise NotImplementedError

    def save(self, d: Path):
        pass

    @staticmethod
    def load(d: Path, meta: dict) -> "Embedder":
        if meta["backend"] == "tfidf":
            return TfidfEmbedder.load(d)
        return STEmbedder(meta["model"], device=meta.get("device"))


class STEmbedder(Embedder):
    name = "st"

    def __init__(self, model: str = "BAAI/bge-m3", device: str | None = None, batch_size: int = 64):
        from sentence_transformers import SentenceTransformer
        self.model_name = model
        # 인덱스를 GPU로 빌드해도 CPU 전용 환경에서 열 수 있게, CUDA가 없으면 CPU로 내린다.
        if device and device.startswith("cuda"):
            import torch
            if not torch.cuda.is_available():
                device = "cpu"
        self.model = SentenceTransformer(model, device=device)
        self.batch_size = batch_size
        # e5 계열은 query:/passage: 접두어가 필요
        self._e5 = "e5" in model.lower()

    def encode(self, texts, is_query=False):
        if self._e5:
            texts = [("query: " if is_query else "passage: ") + t for t in texts]
        v = self.model.encode(texts, batch_size=self.batch_size, normalize_embeddings=True,
                              show_progress_bar=len(texts) > 500, convert_to_numpy=True)
        return v.astype(np.float32)


class TfidfEmbedder(Embedder):
    name = "tfidf"

    def __init__(self):
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=1,
                                   max_features=200_000, sublinear_tf=True)

    def fit(self, texts):
        self.vec.fit(texts)
        return self

    def encode(self, texts, is_query=False):
        from sklearn.preprocessing import normalize
        return normalize(self.vec.transform(texts))  # scipy sparse, L2 정규화

    def save(self, d: Path):
        with open(d / "tfidf.pkl", "wb") as f:
            pickle.dump(self.vec, f)

    @classmethod
    def load(cls, d: Path):
        obj = cls.__new__(cls)
        with open(d / "tfidf.pkl", "rb") as f:
            obj.vec = pickle.load(f)
        return obj
