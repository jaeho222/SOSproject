"""⑤ 판결·검증 → ⑥ 결재로 넘기는 최종 결과.

[초안 · 장건희] 공용 스키마라 팀 합의 후 확정. 결재 화면 담당과 필드 맞출 것.
"""
from typing import Literal, Optional

from pydantic import BaseModel, Field

RiskLevel = Literal["high", "medium", "low"]
FindingStatus = Literal["위험 후보", "추가 검토 필요"]
Overall = Literal["위험 후보", "추가 검토 필요", "특이 위험 미발견"]


class SourceRef(BaseModel):
    id: str
    title: str
    source: Optional[str] = None


class Finding(BaseModel):
    id: str
    status: FindingStatus = Field(description="근거 ID가 검증되면 '위험 후보', 아니면 '추가 검토 필요'")
    risk_level: RiskLevel
    confidence: RiskLevel
    title: str
    problem: str = Field(description="무엇이 왜 문제인지 한 줄 (결재자용)")
    explanation: str
    evidence: list[SourceRef] = Field(default_factory=list, description="검증을 통과한 근거와 출처")
    candidate_ids: list[str] = Field(default_factory=list)
    bboxes: list[list[float]] = Field(default_factory=list, description="결재 화면 표시용 위치 (0~1 정규화)")
    suggestion: Optional[str] = Field(default=None, description="대체 문구나 수정 방향")
    notes: list[str] = Field(default_factory=list, description="코드 검증이 남긴 메모 (근거 누락, 채널 가중 등)")


class Verdict(BaseModel):
    upload_id: str
    overall: Overall
    approver_summary: str = Field(description="결재자용 한 줄 요약")
    findings: list[Finding] = Field(default_factory=list)
    model: str
    effort: str
    refused: bool = False
    refusal_category: Optional[str] = None
    notes: list[str] = Field(default_factory=list)
