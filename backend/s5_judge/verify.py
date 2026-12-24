"""⑤ 코드 검증: 모델 판결을 규칙으로 검사해 최종 Verdict를 만든다. (모델 호출 없음)

규칙
1. 근거 ID 검증: 판결이 인용한 evidence_ids가 **모두** 검색 결과에 있어야 '위험 후보'.
   하나라도 없는 ID가 섞이거나 인용이 비어 있으면 '추가 검토 필요'
   (존재하지 않는 근거에 기댄 주장을 검증된 경고처럼 보이지 않게 하기 위함).
2. 후보 ID 검증: 중복과 존재하지 않는 후보 ID를 버리고, 남은 후보의 페이지·bbox를 위치로 붙인다.
3. 채널 가중: 채널 값이 '되돌리기 어려운 채널' 목록과 **정확히 일치**할 때만
   '위험 후보' 항목의 위험도를 한 단계 올린다. (부분 일치는 '버스킹', '라이브방송'까지 잡아서 쓰지 않음)
4. 종합 판정: 위험 후보가 하나라도 있으면 '위험 후보',
   검토 필요 항목만 있으면 '추가 검토 필요', 아무것도 없으면 '특이 위험 미발견'.
5. 결재자 요약 보정: 검증 때문에 종합 판정이 모델 결론과 달라지면 요약을 코드가 다시 쓰고,
   일부 항목만 검토로 내려간 경우에는 그 사실을 요약에 덧붙인다. 모델 원래 요약은 notes에 남긴다.
"""

from __future__ import annotations

from typing import Any

from s5_judge.inputs import JudgeCandidates, JudgeEvidence
from shared.schemas.verdict import Finding, Location, SourceRef, Verdict

# ① 입력의 채널 선택지 중 게시 후 고치거나 내리기 어려운 것 (정확히 일치할 때만 가중)
# [제안] 채널 선택지는 ① 담당과 확정 필요
HARD_TO_REVERT_CHANNELS = frozenset(
    {
        "현수막",
        "인쇄물",
        "옥외광고",
        "대중교통광고",
        "전광판",
        "TV",
        "라디오",
        "포장재",
    }
)
SOFT_CHANNELS = frozenset({"SNS", "웹", "앱", "이메일", "유튜브", "블로그"})
CHANNELS = HARD_TO_REVERT_CHANNELS | SOFT_CHANNELS
_UP = {"low": "medium", "medium": "high", "high": "high"}
_ORDER = {"high": 0, "medium": 1, "low": 2}


def is_hard_to_revert(channel: str | None) -> bool:
    return bool(channel) and channel.strip() in HARD_TO_REVERT_CHANNELS


def verify(
    raw: dict[str, Any],
    meta_channel: str | None,
    upload_id: str,
    candidates: JudgeCandidates,
    evidence: JudgeEvidence,
    model: str,
    effort: str,
) -> Verdict:
    evidence_by_id = {e.id: e for e in evidence.evidence}
    candidate_by_id = {c.id: c for c in candidates.candidates}
    hard_channel = is_hard_to_revert(meta_channel)
    notes: list[str] = []
    findings: list[Finding] = []

    if meta_channel and meta_channel.strip() not in CHANNELS:
        notes.append(f"채널 '{meta_channel}'이 정해진 선택지에 없어 채널 가중을 적용하지 않음")

    raw_findings = raw.get("findings", []) or []
    for i, f in enumerate(raw_findings, start=1):
        finding_notes: list[str] = []

        cited = list(dict.fromkeys(f.get("evidence_ids", [])))  # 중복 제거, 순서 유지
        valid = [eid for eid in cited if eid in evidence_by_id]
        invalid = [eid for eid in cited if eid not in evidence_by_id]
        if invalid:
            status = "추가 검토 필요"
            finding_notes.append(
                f"검색 결과에 없는 근거 ID를 인용함: {', '.join(invalid)} — 설명 전체를 사람이 확인해야 함"
            )
        elif not valid:
            status = "추가 검토 필요"
            finding_notes.append("인용한 근거가 없어 사람 검토가 필요함")
        else:
            status = "위험 후보"

        requested = list(dict.fromkeys(f.get("candidate_ids", [])))
        cand_ids = [cid for cid in requested if cid in candidate_by_id]
        dropped = [cid for cid in requested if cid not in candidate_by_id]
        if dropped:
            finding_notes.append(f"존재하지 않는 후보 ID를 제외함: {', '.join(dropped)}")
        locations = [
            Location(candidate_id=cid, page=candidate_by_id[cid].page, bbox=candidate_by_id[cid].bbox)
            for cid in cand_ids
        ]

        risk = f.get("risk_level", "low")
        if hard_channel and status == "위험 후보" and risk != "high":
            risk = _UP[risk]
            finding_notes.append(f"되돌리기 어려운 채널({meta_channel})이라 위험도를 한 단계 올림")

        findings.append(
            Finding(
                id=f"f{i}",
                status=status,
                risk_level=risk,
                confidence=f.get("confidence", "low"),
                title=f.get("title", ""),
                problem=f.get("problem", ""),
                explanation=f.get("explanation", ""),
                evidence=[
                    SourceRef(
                        id=eid, title=evidence_by_id[eid].display_title(), source=evidence_by_id[eid].source or None
                    )
                    for eid in valid
                ],
                candidate_ids=cand_ids,
                locations=locations,
                suggestion=f.get("suggestion") or None,
                notes=finding_notes,
            )
        )

    # 위험 후보를 먼저, 그 안에서 위험도 높은 순
    findings.sort(key=lambda x: (x.status != "위험 후보", _ORDER[x.risk_level]))
    for n, f in enumerate(findings, start=1):
        f.id = f"f{n}"

    n_risk = sum(f.status == "위험 후보" for f in findings)
    n_review = len(findings) - n_risk
    if n_risk:
        overall = "위험 후보"
    elif findings:
        overall = "추가 검토 필요"
    else:
        overall = "특이 위험 미발견"
        if not evidence.evidence:
            notes.append("검색된 근거가 없어 맥락 DB 기준 확인 범위가 제한적임")

    summary = _reconcile_summary(raw.get("approver_summary", ""), overall, raw_findings, n_risk, n_review, notes)

    return Verdict(
        upload_id=upload_id,
        overall=overall,
        approver_summary=summary,
        findings=findings,
        model=model,
        effort=effort,
        notes=notes,
    )


def _reconcile_summary(
    model_summary: str, overall: str, raw_findings: list, n_risk: int, n_review: int, notes: list[str]
) -> str:
    """검증 결과와 모델 요약이 어긋나지 않게 맞춘다."""
    model_overall = "위험 후보" if raw_findings else "특이 위험 미발견"
    if overall != model_overall:
        # 모델은 위험을 주장했지만 근거가 하나도 검증되지 않은 경우
        notes.append(f"모델 원래 요약(근거 검증 실패로 대체함): {model_summary}")
        return (
            f"자동 판결이 제시한 위험 {n_review}건은 검색된 근거로 확인되지 않았습니다. "
            "확정된 위험은 아니지만, 게시 전 담당자가 직접 검토해 주세요."
        )
    if n_review and n_risk:
        return (
            f"{model_summary} (단, {n_review}건은 근거를 확인하지 못해 '추가 검토 필요'로 따로 분류했습니다.)"
            if model_summary
            else f"위험 후보 {n_risk}건, 근거 미확인으로 추가 검토가 필요한 항목 {n_review}건이 있습니다."
        )
    return model_summary
