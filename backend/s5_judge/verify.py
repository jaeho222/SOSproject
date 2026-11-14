"""⑤ 코드 검증: 모델 판결을 규칙으로 검사해 최종 Verdict를 만든다. (모델 호출 없음)

규칙
1. 근거 ID 검증: 판결이 인용한 evidence_ids 중 검색 결과에 실제로 있는 것만 남긴다.
   하나도 남지 않으면 그 항목은 '추가 검토 필요' (모델이 근거 없이 주장한 위험).
2. 후보 ID 검증: 존재하지 않는 후보 ID는 버리고, 남은 후보의 bbox를 결재 화면용으로 붙인다.
3. 채널 가중: 현수막·인쇄물·방송처럼 되돌리기 어려운 채널이면 위험도를 한 단계 올린다.
4. 종합 판정: 위험 후보가 하나라도 있으면 '위험 후보',
   검토 필요 항목만 있으면 '추가 검토 필요', 아무것도 없으면 '특이 위험 미발견'.
"""
from __future__ import annotations

from typing import Any, Optional

from shared.schemas.candidates import Candidates
from shared.schemas.evidence import Evidence
from shared.schemas.verdict import Finding, SourceRef, Verdict

# 게시 후 고치거나 내리기 어려운 채널 (부분 문자열로 비교)
HARD_TO_REVERT_CHANNELS = ("현수막", "인쇄", "방송", "옥외", "버스", "지하철", "전광판", "TV", "라디오", "포장")
_UP = {"low": "medium", "medium": "high", "high": "high"}


def is_hard_to_revert(channel: Optional[str]) -> bool:
    if not channel:
        return False
    return any(key.lower() in channel.lower() for key in HARD_TO_REVERT_CHANNELS)


def verify(
    raw: dict[str, Any],
    meta_channel: Optional[str],
    upload_id: str,
    candidates: Candidates,
    evidence: Evidence,
    model: str,
    effort: str,
) -> Verdict:
    evidence_by_id = {e.id: e for e in evidence.evidence}
    candidate_by_id = {c.id: c for c in candidates.items}
    hard_channel = is_hard_to_revert(meta_channel)
    notes: list[str] = []
    findings: list[Finding] = []

    for i, f in enumerate(raw.get("findings", []), start=1):
        finding_notes: list[str] = []

        cited = list(dict.fromkeys(f.get("evidence_ids", [])))  # 중복 제거, 순서 유지
        valid = [eid for eid in cited if eid in evidence_by_id]
        invalid = [eid for eid in cited if eid not in evidence_by_id]
        if invalid:
            finding_notes.append(f"검색 결과에 없는 근거 ID를 제외함: {', '.join(invalid)}")
        if valid:
            status = "위험 후보"
        else:
            status = "추가 검토 필요"
            finding_notes.append("확인된 근거가 없어 사람 검토가 필요함")

        cand_ids = [cid for cid in f.get("candidate_ids", []) if cid in candidate_by_id]
        dropped = [cid for cid in f.get("candidate_ids", []) if cid not in candidate_by_id]
        if dropped:
            finding_notes.append(f"존재하지 않는 후보 ID를 제외함: {', '.join(dropped)}")
        bboxes = [candidate_by_id[cid].bbox for cid in cand_ids if candidate_by_id[cid].bbox]

        risk = f.get("risk_level", "low")
        if hard_channel and status == "위험 후보" and risk != "high":
            risk = _UP[risk]
            finding_notes.append(f"되돌리기 어려운 채널({meta_channel})이라 위험도를 한 단계 올림")

        findings.append(Finding(
            id=f"f{i}",
            status=status,
            risk_level=risk,
            confidence=f.get("confidence", "low"),
            title=f.get("title", ""),
            problem=f.get("problem", ""),
            explanation=f.get("explanation", ""),
            evidence=[
                SourceRef(id=eid, title=evidence_by_id[eid].display_title(),
                          source=evidence_by_id[eid].source or None)
                for eid in valid
            ],
            candidate_ids=cand_ids,
            bboxes=bboxes,
            suggestion=f.get("suggestion") or None,
            notes=finding_notes,
        ))

    # 위험도 높은 순으로 정렬 (위험 후보가 검토 필요보다 먼저)
    order = {"high": 0, "medium": 1, "low": 2}
    findings.sort(key=lambda x: (x.status != "위험 후보", order[x.risk_level]))
    for n, f in enumerate(findings, start=1):
        f.id = f"f{n}"

    if any(f.status == "위험 후보" for f in findings):
        overall = "위험 후보"
    elif findings:
        overall = "추가 검토 필요"
    else:
        overall = "특이 위험 미발견"
        if not evidence.evidence:
            notes.append("검색된 근거가 없어 맥락 DB 기준 확인 범위가 제한적임")

    return Verdict(
        upload_id=upload_id,
        overall=overall,
        approver_summary=raw.get("approver_summary", ""),
        findings=findings,
        model=model,
        effort=effort,
        notes=notes,
    )
