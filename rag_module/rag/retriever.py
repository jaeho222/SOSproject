"""인덱스 빌드와 검색.

검색 결과는 VLM 최종 판단 단계(파이프라인 5단계)에 그대로 넣을 수 있는 형태로 만든다.
"""
from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from .embed import STEmbedder, TfidfEmbedder
from .lexicon import Lexicon
from .loaders import load_file, Doc, LexEntry
from .store import VectorStore


# --------------------------------------------------------------------------
# 빌드
# --------------------------------------------------------------------------

def build_index(inputs: list[str], out: str, backend: str = "st", model: str = "BAAI/bge-m3",
                max_per_cat: int = 1500, min_lex_freq: int = 3, formats: dict | None = None,
                seed: int = 42, device: str | None = None, log=print):
    random.seed(seed)
    formats = formats or {}
    all_docs: list[Doc] = []
    seed_lex: list[LexEntry] = []
    auto_lex: list[LexEntry] = []
    report = []
    for p in inputs:
        docs, lex, fmt = load_file(p, formats.get(Path(p).name))
        report.append({"file": str(p), "format": fmt, "docs": len(docs), "lexicon": len(lex)})
        log(f"  {Path(p).name:40s} 형식={fmt:8s} 문서 {len(docs):>7,}  표현 {len(lex):>6,}")
        all_docs += docs
        for e in lex:
            (seed_lex if e.status != "auto" else auto_lex).append(e)

    # 예시 문장은 (출처, 카테고리)별로 최대 max_per_cat 개만 샘플링 → 인덱스 크기 조절 + 카테고리 균형
    cases = [d for d in all_docs if d.kind == "case"]
    buckets = defaultdict(list)
    for d in all_docs:
        if d.kind == "example":
            buckets[(d.source, d.categories[0] if d.categories else "")].append(d)
    examples = []
    for key, items in buckets.items():
        if max_per_cat and len(items) > max_per_cat:
            items = random.sample(items, max_per_cat)
        examples += items
    docs = cases + examples
    log(f"  → 사례 {len(cases):,}건, 예시 {len(examples):,}건 인덱싱 (카테고리당 최대 {max_per_cat})")

    embedder = TfidfEmbedder() if backend == "tfidf" else STEmbedder(model, device=device)
    store = VectorStore.build(embedder, [d.to_dict() for d in docs])
    lexicon = Lexicon.build(seed_lex, auto_lex, min_freq=min_lex_freq)

    outd = Path(out)
    meta = {"backend": backend, "model": model if backend == "st" else "char-tfidf",
            "device": device, "built_at": datetime.now().isoformat(timespec="seconds"),
            "inputs": report, "n_cases": len(cases), "n_examples": len(examples),
            "lexicon": lexicon.stats()}
    store.save(outd, meta)
    lexicon.save(outd / "lexicon.json")
    # 자동 추출 표현은 사람이 검수해야 하므로 따로 뽑아둔다
    autos = [e.to_dict() for e in lexicon.entries if e.status == "auto"]
    (outd / "lexicon_auto_review.json").write_text(json.dumps(autos, ensure_ascii=False, indent=1),
                                                   encoding="utf-8")
    log(f"  → 표현 사전 {lexicon.stats()['total']:,}개 (seed {lexicon.stats()['seed']}, "
        f"자동추출 {lexicon.stats()['auto']} → lexicon_auto_review.json 에서 검수)")
    return meta


# --------------------------------------------------------------------------
# 검색
# --------------------------------------------------------------------------

class Retriever:
    def __init__(self, index_dir: str):
        d = Path(index_dir)
        self.store, self.meta = VectorStore.load(d)
        self.lexicon = Lexicon.load(d / "lexicon.json")

    def retrieve(self, copy_text: str = "", ocr_texts: list[str] | None = None,
                 image_description: str = "", suspicions: list[str] | None = None,
                 k_cases: int = 5, k_examples: int = 10, min_score: float | None = None) -> dict:
        """
        copy_text         : 마케팅 문구
        ocr_texts         : 이미지에서 OCR로 뽑은 텍스트 (변형본 OCR 결과 포함 권장)
        image_description : VLM 1차 분석의 이미지 설명
        suspicions        : VLM 1차 분석이 뽑은 의심 요소 문장들
        """
        ocr_texts = ocr_texts or []
        suspicions = suspicions or []

        # 1) 표현 사전 매칭 (문구 + OCR)
        lex_hits = []
        for field, t in [("copy", copy_text)] + [(f"ocr[{i}]", t) for i, t in enumerate(ocr_texts)]:
            for h in self.lexicon.match(t):
                lex_hits.append({**h, "field": field})

        # 2) 사례 검색: 의심 요소 + 이미지 설명 + 문구 + 매칭된 표현
        lex_terms = " ".join(dict.fromkeys(h["term"] for h in lex_hits))
        case_query = " ".join(x for x in [" ".join(suspicions), image_description, copy_text,
                                          " ".join(ocr_texts), lex_terms] if x)
        cases = self.store.search(case_query, k=k_cases, kind="case")

        # 3) 예시 문장 검색: 문구/OCR이 실제 혐오·편견 문장과 얼마나 닮았는지
        ex_query = " ".join(x for x in [copy_text, " ".join(ocr_texts), " ".join(suspicions)] if x)
        examples = [e for e in self.store.search(ex_query, k=k_examples, kind="example") if e["score"] > 0]

        if min_score is not None:
            cases = [c for c in cases if c["score"] >= min_score]
            examples = [e for e in examples if e["score"] >= min_score]

        # 4) 예시 문장 카테고리 투표 (점수 가중)
        votes = Counter()
        for e in examples:
            for c in e["categories"]:
                votes[c] += max(e["score"], 0)
        total = sum(votes.values()) or 1
        vote = {c: round(v / total, 3) for c, v in votes.most_common()}

        return {
            "lexicon_hits": lex_hits,
            "similar_cases": [_slim_case(c) for c in cases],
            "similar_examples": [{"score": round(e["score"], 3), "text": e["text"],
                                  "categories": e["categories"], "label": e["label"],
                                  "source": e["source"]} for e in examples],
            "example_category_vote": vote,
            "query": {"cases": case_query, "examples": ex_query},
        }


def _slim_case(c):
    x = c.get("extra", {})
    return {"score": round(c["score"], 3), "사례명": x.get("사례명"), "문제요소": x.get("문제요소"),
            "설명": x.get("설명"), "유형": x.get("유형"), "카테고리": c["categories"],
            "발행주체": x.get("발행주체"), "결과": x.get("결과"), "출처": x.get("출처")}


# --------------------------------------------------------------------------
# VLM 프롬프트용 컨텍스트
# --------------------------------------------------------------------------

def to_prompt_context(r: dict, max_examples: int = 5) -> str:
    """retrieve() 결과를 VLM 최종 판단 프롬프트에 붙일 한국어 텍스트로 변환."""
    lines = ["[참고 자료: 검색 결과]"]
    if r["lexicon_hits"]:
        lines.append("\n■ 표현 사전 매칭")
        for h in r["lexicon_hits"]:
            amb = " ※일반어로도 쓰임: 맥락 확인 필요" if h["ambiguous"] else ""
            auto = " (자동추출·미검수)" if h["status"] == "auto" else ""
            lines.append(f"- '{h['matched']}' → 사전 표현 '{h['term']}' [{', '.join(h['categories'])}] "
                         f"{h['meaning']}{amb}{auto} (위치: {h['field']})")
    else:
        lines.append("\n■ 표현 사전 매칭: 없음")
    if r["similar_cases"]:
        lines.append("\n■ 유사한 과거 논란 사례")
        for c in r["similar_cases"]:
            lines.append(f"- ({c['score']}) {c['사례명']}: {c['문제요소']} "
                         f"[{', '.join(c['카테고리'])}] 결과: {c['결과'] or '-'} 출처: {c['출처'] or '-'}")
    if r["similar_examples"]:
        lines.append("\n■ 의미가 비슷한 실제 혐오·편견 문장 (상위)")
        for e in r["similar_examples"][:max_examples]:
            lines.append(f"- ({e['score']}) [{', '.join(e['categories'])}] {e['text']}")
        lines.append(f"  카테고리 분포: {r['example_category_vote']}")
    lines.append("\n위 자료는 참고용이다. 사전 매칭이나 유사도만으로 단정하지 말고, "
                 "광고의 맥락(업종, 타깃, 표현 의도)을 고려해 '이렇게 읽힐 가능성'을 판단하라.")
    return "\n".join(lines)
