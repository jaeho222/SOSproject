from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from shared.schemas.verdict import Finding, Overall

ReviewStatus = Literal["analyzing", "pending", "approved", "rejected", "revision_requested", "failed"]
StageKey = Literal["preprocess", "ocr", "detect", "retrieve", "judge"]
StageStatus = Literal["pending", "running", "waiting", "done", "degraded", "failed", "skipped"]
Source = Literal["live", "recorded", "example"]
JobStatus = Literal["queued", "running", "done", "failed"]
EventAction = Literal[
    "submitted",
    "analyzed",
    "analysis_failed",
    "rerun_requested",
    "regenerated",
    "resubmitted",
    "approved",
    "rejected",
    "revision_requested",
]

__all__ = ["Finding"]


class ReviewRow(BaseModel):
    id: uuid.UUID
    no: int
    title: str
    requester: str
    file_name: str
    post_date: date | None
    channel: str | None
    revision: int
    is_sample: bool
    status: ReviewStatus
    overall: Overall | None
    findings: list[Finding]
    pages: int
    running_stage: StageKey | None
    created_at: datetime
    updated_at: datetime


class ReviewList(BaseModel):
    items: list[ReviewRow]
    counts: dict[str, int]


class PageOut(BaseModel):
    page: int
    width: int
    height: int


class Evidence(BaseModel):
    id: str
    kind: Literal["lexicon", "case", "calendar", "example"]
    category: list[str]
    title: str = ""
    text: str
    matched: str | None = None
    ambiguous: bool | None = None
    result: str | None = None
    date: str | None = None
    source: str = ""
    score: float
    matched_from: list[str]
    cited: bool = False


class StageOut(BaseModel):
    key: StageKey
    status: StageStatus
    source: Source
    attempts: int
    detail: str | None
    error: str | None
    seconds: float | None


class EventOut(BaseModel):
    id: int
    action: EventAction
    actor: str
    comment: str
    created_at: datetime


class VersionOut(BaseModel):
    id: uuid.UUID
    no: int
    revision: int
    status: ReviewStatus
    overall: Overall | None


class RegenerationOut(BaseModel):
    id: uuid.UUID
    status: JobStatus
    requested_by: str
    error: str | None
    created_at: datetime


class ReviewDetail(ReviewRow):
    copy_text: str
    target_country: str
    analysis_no: int
    summary: str | None
    notes: list[str]
    refused: bool
    judge_model: str | None
    page_images: list[PageOut]
    ocr_texts: list[str]
    evidence: list[Evidence]
    stages: list[StageOut]
    events: list[EventOut]
    versions: list[VersionOut]
    regenerations: list[RegenerationOut]


class ReviewCreated(BaseModel):
    id: uuid.UUID
    no: int
    status: ReviewStatus


class DecisionIn(BaseModel):
    action: Literal["approved", "rejected", "revision_requested"]
    reviewer: str = Field(max_length=40)
    comment: str = Field(default="", max_length=2000)
    analysis_no: int = Field(description="결재자가 화면에서 본 분석 번호. 그 사이 바뀌었으면 409")


class RerunIn(BaseModel):
    stage: StageKey
    actor: str = Field(min_length=1, max_length=40)


class ActorIn(BaseModel):
    actor: str = Field(min_length=1, max_length=40)


class CheckIn(BaseModel):
    text: str = Field(default="", max_length=2000)
    post_date: date | None = None
    target_country: str = Field(default="KR", pattern="^[A-Za-z]{2}$")


class NearbyReview(BaseModel):
    id: uuid.UUID
    title: str
    post_date: date


class CalendarDay(BaseModel):
    date: date
    name: str
    description: str
    source: str
    reviews: list[NearbyReview]


class CaseCard(BaseModel):
    id: str
    title: str
    issuer: str
    categories: list[str]
    element: str
    description: str
    result: str
    date: str
    source: str
    source_checked: str | None


class CalendarEntry(BaseModel):
    date: str
    name: str
    description: str
    source: str


class ContextSummary(BaseModel):
    cases: list[CaseCard]
    lexicon: dict[str, int]
    lexicon_total: int
    calendar: list[CalendarEntry]
    examples: int


class ServerStatus(BaseModel):
    """워커가 켜져 있는지, 어떤 단계를 실제로 돌릴 수 있는지"""

    worker: bool
    detect: bool
    judge: bool
    regenerate: bool
    ocr: bool


class OpsStage(BaseModel):
    stage: str
    model: str
    calls: int
    failures: int
    input_tokens: int
    output_tokens: int
    p50_ms: int
    p95_ms: int
    cost_usd: float


class OpsSummary(BaseModel):
    spent_today_usd: float
    daily_budget_usd: float
    jobs: dict[str, int]
    incomplete_stages: dict[str, int]
    stages: list[OpsStage]
    status: ServerStatus
