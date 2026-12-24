"""④ 맥락 검색과 ⑤ 근거 검증의 품질을 잰다.

python -m evals.retrieval                     # 재고 기준선(baseline.json)과 비교. 나빠지면 실패
python -m evals.retrieval --calibrate         # 최소 점수를 어디에 둘지 보정 문구로 살펴본다
python -m evals.retrieval --embedder bge-m3   # 모델이 있는 환경에서. 기준선과 비교하지 않는다
python -m evals.retrieval --update            # 품질이 좋아졌을 때만 기준선을 바꾼다
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

from sqlalchemy.orm import Session

from app.db import SessionLocal
from s4_retrieve import store
from s4_retrieve.embed import Embedder, get_embedder
from s4_retrieve.load import load_context
from s4_retrieve.retriever import retrieve
from s5_judge.inputs import parse_candidates, parse_evidence
from s5_judge.verify import verify

HERE = Path(__file__).resolve().parent
CASES = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
SAMPLES = HERE.parent / "samples"
# 값이 클수록 나쁜 지표. 나머지는 클수록 좋다.
LOWER_IS_BETTER = ("false_alarm",)


def ranks(session: Session, embedder: Embedder, items: list[dict]) -> list[int | None]:
    """벡터 검색만으로 기대한 사례가 몇 위에 나오는지 (1부터)"""
    out = []
    for item in items:
        keys = [c["key"] for c in store.search(session, embedder, item["text"], "case", 18)]
        out.append(next((i for i, k in enumerate(keys, 1) if k in item["cases"]), None))
    return out


def recall_at(found: list[int | None], k: int) -> float:
    return sum(r is not None and r <= k for r in found) / len(found)


def evidence_for(session: Session, embedder: Embedder | None, text: str) -> list[dict]:
    return retrieve(session, {"text": text}, embedder)["evidence"]


def measure(session: Session, embedder: Embedder) -> tuple[dict[str, float], list[str]]:
    metrics: dict[str, float] = {}
    misses: list[str] = []
    for split in ("calibration", "held_out"):
        risky, benign = CASES[split]["risky"], CASES[split]["benign"]
        found = ranks(session, embedder, risky)
        metrics[f"{split}.recall_at_1"] = recall_at(found, 1)
        metrics[f"{split}.recall_at_3"] = recall_at(found, 3)
        metrics[f"{split}.mrr"] = sum(1 / r for r in found if r) / len(found)
        for name, used in (("evidence_recall", embedder), ("evidence_recall_lexicon_only", None)):
            hits = 0
            for item in risky:
                ok = {e["id"] for e in evidence_for(session, used, item["text"])} & set(item["cases"])
                hits += bool(ok)
                if used and not ok:
                    misses.append(f"[{split}] 근거 못 찾음: {item['text']}")
            metrics[f"{split}.{name}"] = hits / len(risky)
        alarms = 0
        for text in benign:
            if got := evidence_for(session, embedder, text):
                alarms += 1
                misses.append(f"[{split}] 평범한 문구에 근거가 붙음: {text} → {', '.join(e['id'] for e in got)}")
        metrics[f"{split}.false_alarm"] = alarms / len(benign)

    lexicon = CASES["lexicon"]
    metrics["lexicon.evasion_recall"] = sum(
        f"lex:{x['term']}" in {e["id"] for e in evidence_for(session, None, x["text"])} for x in lexicon["evasion"]
    ) / len(lexicon["evasion"])
    metrics["lexicon.false_alarm"] = sum(bool(evidence_for(session, None, t)) for t in lexicon["near_words"]) / len(
        lexicon["near_words"]
    )

    recorded = CASES["recorded"]
    detect = json.loads((SAMPLES / recorded["detect"]).read_text(encoding="utf-8"))["candidates"]
    detect["ocr_texts"] = [t["text"] for p in detect["pages"] for t in p["texts"]]
    out = retrieve(session, {**detect, "post_date": recorded["post_date"]}, embedder)
    got = {e["id"] for e in out["evidence"]}
    metrics["recorded.evidence_recall"] = len(got & set(recorded["expected"])) / len(recorded["expected"])

    metrics["citation.blocked"], metrics["citation.kept"] = citation_guard(session, embedder)
    return {k: round(v, 3) for k, v in metrics.items()}, misses


def citation_guard(session: Session, embedder: Embedder) -> tuple[float, float]:
    """예시 판결의 근거 id를 하나씩 지어낸 id로 바꾸거나 모두 지운다.

    blocked: 바꾼 판결이 '추가 검토 필요'로 내려간 비율, kept: 고치지 않은 판결이 그대로 남은 비율
    """
    blocked, kept = [], []
    for sample in json.loads((SAMPLES / "samples.json").read_text(encoding="utf-8")):
        findings = [f for f in sample.get("judge", {}).get("findings", []) if f["evidence_ids"]]
        if not findings:
            continue
        detect = json.loads((SAMPLES / f"{sample['key']}.detect.json").read_text(encoding="utf-8"))
        detect = detect["candidates"] if isinstance(detect["candidates"], dict) else detect
        evidence = retrieve(session, {**detect, "text": sample["text"], "post_date": sample["post_date"]}, embedder)

        def status(finding: dict, detect=detect, evidence=evidence) -> str:
            raw = {"findings": [finding], "approver_summary": ""}
            return verify(raw, None, "eval", parse_candidates(detect), parse_evidence(evidence), "-", "-").overall

        for f in findings:
            kept.append(status(f) == "위험 후보")
            for i in range(len(f["evidence_ids"])):
                broken = copy.deepcopy(f)
                broken["evidence_ids"][i] = "case:지어낸-근거"
                blocked.append(status(broken) == "추가 검토 필요")
            blocked.append(status({**f, "evidence_ids": []}) == "추가 검토 필요")
    return sum(blocked) / len(blocked), sum(kept) / len(kept)


def calibrate(session: Session, embedder: Embedder) -> None:
    def top(text: str) -> float:
        found = store.search(session, embedder, text, "case", 1)
        return found[0]["score"] if found else 0.0

    # 사전 오탐을 막으려고 모아 둔 문구도 평범한 광고다
    phrases = CASES["calibration"]["benign"] + CASES["lexicon"]["near_words"]
    benign = sorted((top(t) for t in phrases), reverse=True)
    risky = sorted(top(x["text"]) for x in CASES["calibration"]["risky"])
    print(f"평범한 문구 최고 {benign[0]:.3f}, 위험 문구 최저 {risky[0]:.3f} (지금 기준 {embedder.min_score})")
    for cut in (0.08, 0.10, 0.12, 0.13, 0.14, 0.15, 0.20, 0.25, 0.40, 0.50, 0.60):
        false, true = sum(s >= cut for s in benign), sum(s >= cut for s in risky)
        print(f"  {cut:.2f} 이상: 평범한 문구 {false}/{len(benign)}, 위험 문구 {true}/{len(risky)}")


def compare(now: dict[str, float], base: dict[str, float]) -> list[str]:
    worse = []
    for k, v in base.items():
        drop = now[k] - v if k.endswith(LOWER_IS_BETTER) else v - now[k]
        if drop > 0.001:
            worse.append(f"{k}: {v} → {now[k]}")
    return worse


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--embedder", default="ngram", choices=["ngram", "bge-m3"])
    ap.add_argument("--calibrate", action="store_true")
    ap.add_argument("--update", action="store_true")
    a = ap.parse_args()
    embedder = get_embedder(a.embedder)
    with SessionLocal() as session:
        load_context(session)
        store.embed_missing(session, embedder)
        if a.calibrate:
            calibrate(session, embedder)
            return 0
        metrics, misses = measure(session, embedder)
    for k, v in metrics.items():
        print(f"{k:45s} {v:.3f}")
    print(*misses, sep="\n")
    baseline = HERE / "baseline.json"
    if a.update:
        baseline.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    elif a.embedder == "ngram" and (worse := compare(metrics, json.loads(baseline.read_text(encoding="utf-8")))):
        print("\n기준선보다 나빠졌어요:", *worse, sep="\n  ")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
