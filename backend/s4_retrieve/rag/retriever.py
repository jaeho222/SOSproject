"""인덱스 빌드와 검색.

검색 결과는 VLM 최종 판단 단계(파이프라인 5단계)에 그대로 넣을 수 있는 형태로 만든다.
"""
from __future__ import annotations

import json
import random
import re
from collections import Counter, defaultdict
from datetime import datetime, date as _date, timedelta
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

    def apply_live(self, data: dict):
        """Supabase 에서 읽은 사례·표현 사전으로 교체한다 (예시 문장은 인덱스 그대로).
        비어 있는 종류는 건드리지 않아서, 표가 비어 있으면 인덱스에 든 로컬 항목을 계속 쓴다."""
        from .loaders import parse_case, parse_lexicon
        if data.get("case"):
            docs, _ = parse_case(data["case"], "db")
            self.store.replace_kind("case", [d.to_dict() for d in docs])
        if data.get("lexicon"):
            self.lexicon = Lexicon(parse_lexicon(data["lexicon"], "db")[1])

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


    # ----------------------------------------------------------------------
    # 파이프라인용: JSON in → JSON out
    # ----------------------------------------------------------------------
    def retrieve_json(self, payload: dict) -> dict:
        """
        입력 payload
          ocr_texts : ["홍어 택배 특가", ...]          이미지에서 OCR로 뽑은 글자
          copy_text : "..."  (= text)                  (선택) 업로드 때 받은 마케팅 문구
          candidates: [{"id": "c1", "description": "...", "text": "...", "sources": [...], ...}]
                      ③ 탐지 출력 그대로. description(= desc), text, search_hints 를 쓰고 bbox 등은 무시.
          date      : "2026-08-15"  (= post_date)      (선택) 게시일. 주변 기념일 사례를 끌어온다
          country   : "KR"  (= target_country)         (선택) 대상 국가. 국가가 다른 사례는 제외
          date_window_days, k_cases, k_examples        (선택)

        검색 대상 (입력 종류별)
          표현 사전  ← OCR/문구 + 후보 설명 + 후보 search_hints
          사례 카드  ← OCR/문구 + 후보 설명 + 후보 search_hints (hints 는 후보별로 한 문장으로 이어 붙여 검색)
          예시 문장  ← OCR/문구 만 (설명문은 댓글과 성격이 달라 엉뚱한 결과가 섞임)

        출력: {"evidence": [...], "category_vote": {...}}  evidence 항목은 id 로 구분
        """
        k_cases = int(payload.get("k_cases", 5))
        k_examples = int(payload.get("k_examples", 5))
        window = int(payload.get("date_window_days", 3))
        country = str(payload.get("country") or payload.get("target_country") or "").upper()
        post_date = _parse_date(payload.get("date") or payload.get("post_date"))

        texts = []  # (ref, text) — 글자 계열: 문구, OCR, 후보가 읽어 낸 글자
        copy_text = payload.get("copy_text") or payload.get("text")
        if copy_text and str(copy_text).strip():
            texts.append(("copy", str(copy_text)))
        ocr = payload.get("ocr_texts") or ([payload["ocr_text"]] if payload.get("ocr_text") else [])
        for i, t in enumerate(ocr):
            if t and str(t).strip():
                texts.append((f"ocr_{i}", str(t)))
        descs = []  # (ref, text) — 시각 설명 계열
        hints = []  # (ref, text) — ③ 의 search_hints (무엇처럼 보이는지, 검색용 이름). 후보마다 하나로 이어 붙인다
        for j, c in enumerate(payload.get("candidates") or payload.get("items") or []):
            c = c or {}
            ref = str(c.get("id") or f"cand_{j}")
            d = c.get("description") or c.get("desc") or ""
            if str(d).strip():
                descs.append((ref, str(d)))
            hs = c.get("search_hints") or []
            if isinstance(hs, str):
                hs = [hs]
            hs = [str(h).strip() for h in hs if h and str(h).strip()]
            if hs:
                hints.append((ref, " ".join(hs)))
            if c.get("text") and str(c["text"]).strip():   # 후보가 이미지에서 읽어 낸 글자
                texts.append((ref, str(c["text"])))

        evidence: dict[str, dict] = {}

        def add(eid, item, ref):
            if eid in evidence:
                ev = evidence[eid]
                if ref not in ev["matched_from"]:
                    ev["matched_from"].append(ref)
                ev["score"] = max(ev["score"], item.get("score", 0.0))
            else:
                evidence[eid] = {**item, "matched_from": [ref]}

        # 1) 표현 사전 — 글자 + 설명 모두
        # OCR이 단어 단위로 잘라 줘도 두 단어짜리 표현("책상에 탁")을 잡도록 이어 붙인 글자도 검사한다
        ocr_lines = [t for r, t in texts if r.startswith("ocr_")]
        joined = [("ocr_all", " ".join(ocr_lines))] if len(ocr_lines) > 1 else []
        lex_hits = [(ref, h) for ref, t in texts + descs + hints + joined for h in self.lexicon.match(t)]
        if len(ocr_lines) > 1:   # 조각난 OCR: 어순이 바뀌어도 단어가 다 있으면 잡는다
            lex_hits += [("ocr_all", h) for h in self.lexicon.match_tokens(ocr_lines)]
        for ref, h in lex_hits:
            add(f"lex:{h['term']}", {
                "id": f"lex:{h['term']}", "kind": "lexicon", "category": h["categories"],
                "text": h["meaning"] or h["term"], "matched": h["matched"],
                "ambiguous": bool(h["ambiguous"]), "status": h["status"],
                "source": "", "score": 1.0}, ref)

        # 2) 사례 카드 — 입력마다 따로 검색해서 관련 있는 것만 남긴다
        #    기준(bge-m3 기준값): 점수 >= case_min_score 이고, 그 입력의 1위와 차이 <= case_margin
        k_per = int(payload.get("k_cases_per_input", 3))
        min_s = float(payload.get("case_min_score", 0.50))
        margin = float(payload.get("case_margin", 0.10))
        # OCR가 단어 단위로 잘려 오면 낱말 하나로는 점수가 불안정하므로(예: '탁상'),
        # 짧은 OCR 조각은 건너뛰고 OCR 전체를 이어 붙인 한 문장으로 검색한다.
        case_inputs = [(r, t) for r, t in texts
                       if not r.startswith("ocr_") or len(ocr_lines) == 1 or len(t.replace(" ", "")) >= 6]
        case_inputs += joined + descs + hints
        for ref, t in case_inputs:
            hits = [c for c in self.store.search(t, k=k_per, kind="case") if _country_ok(c, country)]
            if not hits:
                continue
            top = hits[0]["score"]
            for c in hits:
                if c["score"] >= min_s and c["score"] >= top - margin:
                    add(c["id"], _case_item(c), ref)

        # 2-c) 직접 검수한 표현 사전에 걸린 단어가 사례의 '관련 키워드'에 있으면 점수와 무관하게 포함
        seed_terms = {i["id"][4:] for i in evidence.values() if i["kind"] == "lexicon" and i["status"] != "auto"}
        if seed_terms:
            for c in self.store.docs:
                if c["kind"] != "case" or not _country_ok(c, country):
                    continue
                if any(t in (c.get("extra", {}).get("관련 키워드") or []) for t in seed_terms):
                    add(c["id"], _case_item({**c, "score": 0.6}), "lexicon")

        # 3) 게시일 주변 기념일 사례 — 문구로 이미 걸린 사례에 날짜가 맞으면 '날짜 일치'로 올린다.
        #    날짜만 맞고 문구가 무관하면 사례는 붙이지 않는다(기념일 항목은 따로 나간다).
        if post_date:
            for c in self.store.docs:
                if c["kind"] != "case" or not _country_ok(c, country) or c["id"] not in evidence:
                    continue
                if _date_hit(c.get("extra", {}).get("기념일", ""), post_date, window):
                    add(c["id"], _case_item({**c, "score": 1.0}), "date")

        # 4) 예시 문장 — 글자 계열 중 '표현 사전에 걸린 입력'만 검색하고,
        #    그 표현이 실제로 들어간 문장만 남긴다 (짧은 광고 문구는 벡터 점수만으로는 구분이 안 됨)
        for ref, t in texts:
            terms = {x for h in self.lexicon.match(t) for x in (h["term"], h["matched"]) if x}
            if not terms:
                continue
            for e in self.store.search(t, k=k_examples * 6, kind="example"):
                if any(x in e["text"] for x in terms):
                    add(e["id"], {"id": e["id"], "kind": "example", "category": e["categories"],
                                  "text": e["text"], "label": e["label"], "source": e["source"],
                                  "score": e["score"]}, ref)

        items = list(evidence.values())
        for it in items:
            it["score"] = round(it["score"], 3)
        lex = [i for i in items if i["kind"] == "lexicon"]
        cases = sorted((i for i in items if i["kind"] == "case"),
                       key=lambda x: ("date" not in x["matched_from"], -x["score"]))
        # 날짜 사례는 점수와 무관하게 남기고, 나머지는 상위 k_cases
        dated = [c for c in cases if "date" in c["matched_from"]]
        rest = [c for c in cases if "date" not in c["matched_from"]][:k_cases]
        exs = sorted((i for i in items if i["kind"] == "example"), key=lambda x: -x["score"])[:k_examples]

        votes = Counter()
        for e in exs:
            for c in e["category"]:
                votes[c] += max(e["score"], 0)
        total = sum(votes.values()) or 1
        return {
            "evidence": lex + dated + rest + exs,
            "category_vote": {c: round(v / total, 3) for c, v in votes.most_common()},
        }



def _slim_case(c):
    x = c.get("extra", {})
    return {"score": round(c["score"], 3), "사례명": x.get("사례명"), "문제요소": x.get("문제요소"),
            "설명": x.get("설명"), "유형": x.get("유형"), "카테고리": c["categories"],
            "발행주체": x.get("발행주체"), "결과": x.get("결과"), "출처": x.get("출처")}


def _case_item(c):
    x = c.get("extra", {})
    return {"id": c["id"], "kind": "case", "category": c["categories"],
            "title": x.get("사례명", ""), "element": x.get("문제요소", ""),
            "text": x.get("설명", "") or x.get("문제요소", ""), "type": x.get("유형", ""),
            "issuer": x.get("발행주체", ""), "result": x.get("결과", ""),
            "source": x.get("출처", ""), "date": x.get("날짜", ""), "anniversary": x.get("기념일", ""), "score": c.get("score", 0.0)}


def _country_ok(c, country):
    """국가가 비어 있는 사례는 전 국가 공통. 지정돼 있으면 대상 국가와 같을 때만 사용."""
    if not country:
        return True
    cs = c.get("extra", {}).get("국가") or []
    return (not cs) or country in cs


def _parse_date(v):
    if not v:
        return None
    m = re.search(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})", str(v))
    if m:
        try:
            return _date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
    return None


def _md(s):
    m = re.search(r"\d{4}[-./](\d{1,2})[-./](\d{1,2})", s) or re.search(r"(\d{1,2})[-./](\d{1,2})", s)
    if not m:
        return None
    try:
        return _date(2000, int(m[1]), int(m[2]))   # 윤년 기준으로 월-일만 비교
    except ValueError:
        return None


def _date_hit(spec, post, window):
    """spec: "08-15" / "8/15" / "2026-08-15" / "08-10~08-20" (범위는 ~). 게시일 ±window 일 안이면 True. (연말·연초 걸침은 미지원)"""
    spec = (spec or "").strip()
    if not spec:
        return False
    parts = spec.split("~")
    a = _md(parts[0])
    b = _md(parts[1]) if len(parts) > 1 else a
    if not a or not b:
        return False
    p = _date(2000, post.month, min(post.day, 29) if post.month == 2 else post.day)
    return a - timedelta(days=window) <= p <= b + timedelta(days=window)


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
