"""Verdict — ⑤ 판결·검증 → ⑥ 결재

⑤ 담당(장건희)이 정하는 형식.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RiskLevel = Literal["high", "medium", "low"]
FindingStatus = Literal["위험 후보", "추가 검토 필요"]
Overall = Literal["위험 후보", "추가 검토 필요", "특이 위험 미발견"]


class _Out(BaseModel):
    # 화면 타입을 만들 때 기본값이 있는 필드도 늘 들어 있다고 적는다
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class SourceRef(_Out):
    id: str
    title: str
    source: str | None = None


class Location(_Out):
    """결재 화면에 표시할 위치. 후보마다 하나씩, bbox가 없어도 페이지는 남긴다."""

    candidate_id: str
    page: int = 0
    bbox: list[float] | None = Field(default=None, description="③ 탐지와 같은 형식: [위, 왼, 아래, 오른], 0~1000")


class Finding(_Out):
    id: str
    status: FindingStatus = Field(description="인용한 근거 ID가 모두 검증되면 '위험 후보', 아니면 '추가 검토 필요'")
    risk_level: RiskLevel
    confidence: RiskLevel
    title: str
    problem: str = Field(description="무엇이 왜 문제인지 한 줄 (결재자용)")
    explanation: str
    evidence: list[SourceRef] = Field(default_factory=list, description="검색 결과에서 확인된 근거와 출처")
    candidate_ids: list[str] = Field(default_factory=list)
    locations: list[Location] = Field(default_factory=list, description="결재 화면 표시 위치 (페이지 포함)")
    suggestion: str | None = Field(default=None, description="대체 문구나 수정 방향")
    notes: list[str] = Field(default_factory=list, description="코드 검증이 남긴 메모 (근거 누락, 채널 가중 등)")


class Verdict(BaseModel):
    upload_id: str
    overall: Overall
    approver_summary: str = Field(description="결재자용 한 줄 요약. 검증으로 판정이 바뀌면 코드가 다시 쓴다")
    findings: list[Finding] = Field(default_factory=list)
    model: str = Field(description="실제로 응답한 모델 (fallback이 돌면 설정값과 다를 수 있음)")
    effort: str
    refused: bool = False
    refusal_category: str | None = None
    notes: list[str] = Field(default_factory=list)
