"""임베딩 두 가지. 어느 것으로 만든 벡터인지 모델 이름으로 구분해 저장한다.

- bge-m3 : 실제 서비스용. 뜻이 비슷한 문장을 찾는다. 모델(약 2.3GB)은 워커에만 있다.
- ngram  : 글자 조각을 해시한 벡터. 내려받을 것이 없어 예시 화면, 테스트, CI에서 쓴다.
           뜻은 모르고 글자가 겹치는지만 본다.
"""

from __future__ import annotations

import re
import zlib
from collections import Counter
from functools import lru_cache
from typing import Protocol

import numpy as np


class Embedder(Protocol):
    name: str
    min_score: float  # 사례로 인정하는 최소 점수
    margin: float  # 1위와 이만큼 넘게 차이 나면 버린다

    def encode(self, texts: list[str]) -> np.ndarray: ...


class NgramEmbedder:
    name = "ngram-v1"
    # 팀이 모아 둔 평범한 광고 문구 50개와 회귀 테스트에서 오탐이 0이 되는 가장 낮은 값
    # (python -m evals.retrieval --calibrate). held_out 문구는 이 값을 정할 때 쓰지 않았다.
    min_score = 0.15
    margin = 0.06
    dim = 2048

    def encode(self, texts):
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in zip(out, texts, strict=True):
            grams: Counter[str] = Counter()
            for word in re.findall(r"[0-9a-z가-힣ㄱ-ㅎ]+", text.lower()):
                padded = f" {word} "
                for n in (2, 3, 4):
                    grams.update(padded[i : i + n] for i in range(len(padded) - n + 1))
            for gram, count in grams.items():
                h = zlib.crc32(gram.encode())
                # 긴 조각이 겹칠수록 우연일 가능성이 낮다
                weight = (1 + np.log(count)) * len(gram.strip())
                row[h % self.dim] += weight if h >> 31 else -weight
            norm = np.linalg.norm(row)
            if norm:
                row /= norm
        return out


class BgeM3Embedder:
    name = "BAAI/bge-m3"
    # 공모전 때 팀이 평범한 광고 문구 40개에 근거가 붙지 않도록 맞춘 값
    min_score = 0.50
    margin = 0.10

    def __init__(self):
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(self.name)

    def encode(self, texts):
        return self.model.encode(texts, normalize_embeddings=True, convert_to_numpy=True).astype(np.float32)


@lru_cache(maxsize=2)
def get_embedder(kind: str) -> Embedder:
    if kind == "ngram":
        return NgramEmbedder()
    if kind == "bge-m3":
        return BgeM3Embedder()
    raise ValueError(f"EMBEDDER는 ngram 또는 bge-m3이어야 합니다: {kind}")
