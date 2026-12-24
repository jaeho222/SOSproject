"""④ 맥락 검색. 입력과 출력은 JSON(dict)이고 파이프라인은 retrieve() 하나만 부른다.

| 근거 | 무엇으로 찾나 | 어느 입력에서 |
| --- | --- | --- |
| 표현 사전 | 글자 매칭(띄어쓰기·특수문자·초성 변형 포함) | 문구, OCR, 후보 글자·묘사·search_hints |
| 논란 사례 | 벡터 검색. 최소 점수 이상이고 1위와 차이가 작은 것 | 위와 같음 |
| 논란 사례 | 사전에 걸린 표현이 사례의 관련 키워드에 있음 | (사전) |
| 기념일 | 게시일 앞뒤 3일 | 게시일 |
| 혐오 예시 문장 | 사전에 걸린 글자가 실제로 들어간 문장만 | 문구, OCR, 후보 글자 |
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from datetime import date, timedelta

from sqlalchemy.orm import Session

from s4_retrieve import store
from s4_retrieve.embed import Embedder
from s4_retrieve.lexicon import Lexicon
from s4_retrieve.loaders import LexEntry

log = logging.getLogger(__name__)
WINDOW_DAYS = 3
K_CASES = 5
K_EXAMPLES = 5
K_PER_INPUT = 3


def retrieve(session: Session, payload: dict, embedder: Embedder | None, *, allow_partial: bool = False) -> dict:
    """
    payload: text, ocr_texts, candidates(③ 출력 그대로), post_date, target_country
    반환: {"evidence": [...], "category_vote": {...}, "warnings": [...]}

    벡터 검색이 실패하면 예외를 던진다. allow_partial이면 사전·기념일 결과만 담고 warnings에 이유를 남긴다.
    검색 실패를 '근거 0건'으로 조용히 넘기지 않기 위해서다. embedder가 None이면 사전·기념일만 찾는다.
    """
    country = str(payload.get("target_country") or "").upper()
    post = parse_date(payload.get("post_date"))
    texts, descriptions, hints = _inputs(payload)
    ocr_lines = [t for ref, t in texts if ref.startswith("ocr_")]
    # OCR이 단어 단위로 잘라 줘도 두 단어짜리 표현("책상에 탁")을 잡도록 이어 붙인 글도 본다
    joined = [("ocr_all", " ".join(ocr_lines))] if len(ocr_lines) > 1 else []

    evidence: dict[str, dict] = {}

    def add(item: dict, ref: str) -> None:
        if known := evidence.get(item["id"]):
            if ref not in known["matched_from"]:
                known["matched_from"].append(ref)
            known["score"] = max(known["score"], item["score"])
        else:
            evidence[item["id"]] = {**item, "matched_from": [ref]}

    # 1) 표현 사전
    lexicon = Lexicon([LexEntry(**e["data"]) for e in store.entries(session, "lexicon")])
    hits = [(ref, h) for ref, t in texts + descriptions + hints + joined for h in lexicon.match(t)]
    if joined:  # 조각난 OCR은 어순이 바뀌어도 단어가 다 있으면 잡는다
        hits += [("ocr_all", h) for h in lexicon.match_tokens(ocr_lines)]
    for ref, h in hits:
        add(
            {
                "id": f"lex:{h['term']}",
                "kind": "lexicon",
                "category": h["categories"],
                "title": h["term"],
                "text": h["meaning"] or h["term"],
                "matched": h["matched"],
                "ambiguous": bool(h["ambiguous"]),
                "source": h["source"],
                "score": 1.0,
            },
            ref,
        )

    # 2) 사전에 걸린 표현이 사례의 관련 키워드에 있으면 점수와 무관하게 포함
    terms = {e["title"] for e in evidence.values()}
    cases = [c for c in store.entries(session, "case") if _in_country(c["data"], country)]
    for c in cases:
        if terms & set(c["data"].get("관련 키워드") or []):
            add(_case(c, 0.6), "lexicon")

    # 3) 벡터 검색
    warnings: list[str] = []
    if embedder is not None:
        try:
            # 짧은 OCR 조각 하나로는 점수가 불안정해서 이어 붙인 문장으로 대신한다
            long_enough = [
                (r, t)
                for r, t in texts
                if not r.startswith("ocr_") or len(ocr_lines) == 1 or len(t.replace(" ", "")) >= 6
            ]
            for ref, t in long_enough + joined + descriptions + hints:
                found = [
                    c
                    for c in store.search(session, embedder, t, "case", K_PER_INPUT)
                    if _in_country(c["data"], country)
                ]
                for c in found:
                    if c["score"] >= embedder.min_score and c["score"] >= found[0]["score"] - embedder.margin:
                        add(_case(c, c["score"]), ref)
            for ref, t in texts:
                words = sorted({x for h in lexicon.match(t) for x in (h["term"], h["matched"]) if x})
                if words:
                    for e in store.search(session, embedder, t, "example", K_EXAMPLES, containing=words):
                        add(_example(e), ref)
        except Exception as error:
            if not allow_partial:
                raise
            log.exception("④ 벡터 검색 실패")
            session.rollback()
            warnings.append(f"사례 검색 실패: {type(error).__name__}. 표현 사전과 기념일만 확인함")

    # 4) 이미 걸린 사례의 기념일이 게시일과 맞으면 표시한다. 날짜만 맞고 문구가 무관한 사례는 붙이지 않는다.
    if post:
        for e in evidence.values():
            if e["kind"] == "case" and near(e.get("anniversary", ""), post):
                e["score"] = 1.0
                e["matched_from"].append("date")
        for c in store.entries(session, "calendar"):
            if _in_country(c["data"], country) and near(c["data"]["날짜"], post):
                add(_calendar(c), "date")

    items = list(evidence.values())
    for e in items:
        e["score"] = round(float(e["score"]), 3)
    by_kind = {k: [e for e in items if e["kind"] == k] for k in ("lexicon", "case", "example", "calendar")}
    dated = [e for e in by_kind["case"] if "date" in e["matched_from"]]
    others = sorted((e for e in by_kind["case"] if e not in dated), key=lambda e: -e["score"])[:K_CASES]
    examples = sorted(by_kind["example"], key=lambda e: -e["score"])[:K_EXAMPLES]
    votes: Counter[str] = Counter()
    for e in examples:
        for c in e["category"]:
            votes[c] += max(e["score"], 0)
    total = sum(votes.values()) or 1
    return {
        "evidence": by_kind["lexicon"] + dated + others + examples + by_kind["calendar"],
        "category_vote": {c: round(v / total, 3) for c, v in votes.most_common()},
        "warnings": warnings,
    }


def ocr_texts_from(preprocessed: dict) -> list[str]:
    """② OCR 결과에서 글자 줄을 뽑는다. 줄마다 따로 검색된다."""
    out = []
    for page in preprocessed.get("pages") or []:
        ocr = page.get("ocr") or {}
        lines = [b.get("text", "") for b in ocr.get("blocks") or []] or (ocr.get("full_text") or "").splitlines()
        out += [t.strip() for t in lines if t and t.strip()]
    return list(dict.fromkeys(out))


def _inputs(payload: dict):
    """(글자 계열, 묘사, 검색 힌트). 각각 (어디서 왔는지, 글) 목록."""
    texts, descriptions, hints = [], [], []
    if (copy := str(payload.get("text") or "")).strip():
        texts.append(("copy", copy))
    texts += [(f"ocr_{i}", str(t)) for i, t in enumerate(payload.get("ocr_texts") or []) if t and str(t).strip()]
    for c in payload.get("candidates") or []:
        ref = str(c["id"])
        if (d := str(c.get("description") or "")).strip():
            descriptions.append((ref, d))
        if words := [str(h).strip() for h in c.get("search_hints") or [] if h and str(h).strip()]:
            hints.append((ref, " ".join(words)))
        if (t := str(c.get("text") or "")).strip():
            texts.append((ref, t))
    return texts, descriptions, hints


def _case(c: dict, score: float) -> dict:
    x = c["data"]
    return {
        "id": c["key"],
        "kind": "case",
        "category": c["categories"],
        "title": x.get("사례명", ""),
        "element": x.get("문제요소", ""),
        "text": x.get("설명") or x.get("문제요소", ""),
        "type": x.get("유형", ""),
        "issuer": x.get("발행주체", ""),
        "result": x.get("결과", ""),
        "source": x.get("출처", ""),
        "date": x.get("날짜", ""),
        "anniversary": x.get("기념일", ""),
        "score": score,
    }


def _example(e: dict) -> dict:
    return {
        "id": e["key"],
        "kind": "example",
        "category": e["categories"],
        "text": e["body"],
        "label": e["data"].get("label"),
        "source": e["data"].get("출처", ""),
        "score": e["score"],
    }


def _calendar(c: dict) -> dict:
    x = c["data"]
    return {
        "id": c["key"],
        "kind": "calendar",
        "category": c["categories"],
        "title": x.get("이름", ""),
        "text": x.get("설명", ""),
        "date": x["날짜"],
        "source": x.get("출처", ""),
        "score": 1.0,
    }


def _in_country(data: dict, country: str) -> bool:
    """국가가 비어 있으면 모든 나라에 해당한다."""
    countries = [str(c).upper() for c in data.get("국가") or []]
    return not country or not countries or country in countries


def parse_date(value) -> date | None:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)) if value else None
    except ValueError:
        return None


def near(spec: str, post: date, window: int = WINDOW_DAYS) -> bool:
    """spec은 "08-15" 또는 "08-13~08-16". 해가 바뀌는 앞뒤도 계산한다."""
    days = re.findall(r"(\d{2})-(\d{2})", spec or "")
    if not days:
        return False
    (m1, d1), (m2, d2) = days[0], days[-1]
    slack = timedelta(days=window)
    for year in (post.year - 1, post.year, post.year + 1):
        start, end = date(year, int(m1), int(d1)), date(year, int(m2), int(d2))
        if end < start:
            end = date(year + 1, int(m2), int(d2))
        if start - slack <= post <= end + slack:
            return True
    return False
