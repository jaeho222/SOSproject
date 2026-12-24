import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Index, Numeric, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TIMESTAMP
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import UserDefinedType

REVIEW_STATUSES = ("analyzing", "pending", "approved", "rejected", "revision_requested", "failed")
STAGE_KEYS = ("preprocess", "ocr", "detect", "retrieve", "judge")
# waiting: 실패해서 곧 다시 함, degraded: 일부만 됨, failed: 여러 번 해도 안 됨
STAGE_STATUSES = ("pending", "running", "waiting", "done", "degraded", "failed", "skipped")
# live: 이 서버에서 실행, recorded: 저장해 둔 실제 모델 출력, example: 사람이 쓴 예시
SOURCES = ("live", "recorded", "example")
JOB_STATUSES = ("queued", "running", "done", "failed")
EVENT_ACTIONS = (
    "submitted",
    "analyzed",
    "analysis_failed",
    "rerun_requested",
    "regenerated",
    "resubmitted",
    "approved",
    "rejected",
    "revision_requested",
)
CONTEXT_KINDS = ("case", "lexicon", "calendar", "example")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Base(DeclarativeBase):
    type_annotation_map = {datetime: TIMESTAMP(timezone=True), str: Text, dict: JSONB(none_as_null=True)}


class Review(Base):
    """검수 문서 한 건. 결재 상태와 최종 판결을 가진다."""

    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint(_in("status", REVIEW_STATUSES), name="reviews_status_check"),
        Index("ix_reviews_status", "status", "post_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    no: Mapped[int] = mapped_column(Identity(), unique=True)
    title: Mapped[str]
    requester: Mapped[str]
    file_name: Mapped[str]
    copy_text: Mapped[str] = mapped_column(default="", server_default="")
    post_date: Mapped[date | None]
    channel: Mapped[str | None]
    target_country: Mapped[str] = mapped_column(default="KR", server_default="KR")

    # 수정 요청을 받고 다시 올린 문서는 앞 문서를 가리킨다. 한 문서에 다음 판은 하나뿐이다.
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("reviews.id"), unique=True)
    revision: Mapped[int] = mapped_column(default=1, server_default="1")
    sample_key: Mapped[str | None] = mapped_column(unique=True)

    status: Mapped[str] = mapped_column(default="analyzing", server_default="analyzing")
    # 분석이 끝날 때마다 1씩 는다. 결재자가 보던 판결이 그 사이 바뀌었는지 확인하는 데 쓴다.
    analysis_no: Mapped[int] = mapped_column(default=0, server_default="0")
    verdict: Mapped[dict | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class ReviewStage(Base):
    """단계별 결과. 끝난 단계의 출력이 남아 있어 실패하면 그 단계부터 이어 간다."""

    __tablename__ = "review_stages"
    __table_args__ = (
        CheckConstraint(_in("key", STAGE_KEYS), name="review_stages_key_check"),
        CheckConstraint(_in("status", STAGE_STATUSES), name="review_stages_status_check"),
        CheckConstraint(_in("source", SOURCES), name="review_stages_source_check"),
    )

    review_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reviews.id"), primary_key=True)
    key: Mapped[str] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(default="pending", server_default="pending")
    source: Mapped[str] = mapped_column(default="live", server_default="live")
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    output: Mapped[dict | None]
    # 여러 쪽 문서를 탐지할 때 끝난 쪽의 결과. 중간에 끊겨도 그 쪽들은 다시 부르지 않는다.
    partial: Mapped[dict | None]
    detail: Mapped[str | None]
    error: Mapped[str | None]
    seconds: Mapped[float | None]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]


class ApprovalEvent(Base):
    """결재 이력. 추가만 된다. 수정·삭제는 DB 트리거가 막는다(migrations 0001)."""

    __tablename__ = "approval_events"
    __table_args__ = (
        CheckConstraint(_in("action", EVENT_ACTIONS), name="approval_events_action_check"),
        Index("ix_approval_events_review", "review_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    review_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reviews.id"))
    action: Mapped[str]
    actor: Mapped[str]
    comment: Mapped[str] = mapped_column(default="", server_default="")
    # 결정 당시 결재자가 본 판결 전체
    snapshot: Mapped[dict | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Regeneration(Base):
    """⑦ 수정안 이미지"""

    __tablename__ = "regenerations"
    __table_args__ = (CheckConstraint(_in("status", JOB_STATUSES), name="regenerations_status_check"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    review_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reviews.id"), index=True)
    status: Mapped[str] = mapped_column(default="queued", server_default="queued")
    fixes: Mapped[list] = mapped_column(JSONB)
    requested_by: Mapped[str]
    file: Mapped[str | None]
    info: Mapped[dict | None]
    error: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Job(Base):
    """작업 큐. 워커는 status와 lease_until로 작업을 집는다."""

    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(_in("status", JOB_STATUSES), name="jobs_status_check"),
        Index("ix_jobs_queue", "id", postgresql_where=text("status IN ('queued', 'running')")),
        # 한 문서를 두 워커가 동시에 분석하지 않는다
        Index(
            "uq_jobs_analyze",
            "review_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running') AND regeneration_id IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    review_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reviews.id"))
    regeneration_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("regenerations.id"))
    status: Mapped[str] = mapped_column(default="queued", server_default="queued")
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    run_after: Mapped[datetime] = mapped_column(server_default=func.now())
    lease_until: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class LlmCall(Base):
    """모델 호출 1회 = 1행. 비용 상한과 운영 화면이 이 표를 읽는다."""

    __tablename__ = "llm_calls"
    __table_args__ = (Index("ix_llm_calls_created", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    review_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("reviews.id"))
    stage: Mapped[str]
    model: Mapped[str]
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    latency_ms: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[float] = mapped_column(Numeric(12, 6), default=0)
    error: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Worker(Base):
    """워커가 살아 있는지와 어떤 키를 갖고 있는지. 화면에서 무엇이 되고 안 되는지 미리 알려준다."""

    __tablename__ = "workers"

    id: Mapped[str] = mapped_column(primary_key=True)
    capabilities: Mapped[dict]
    seen_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ContextEntry(Base):
    """맥락 DB: 논란 사례, 표현 사전, 기념일, (선택) 혐오 예시 문장"""

    __tablename__ = "context_entries"
    __table_args__ = (
        CheckConstraint(_in("kind", CONTEXT_KINDS), name="context_entries_kind_check"),
        Index("ix_context_entries_kind", "kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]
    key: Mapped[str] = mapped_column(unique=True)
    data: Mapped[dict] = mapped_column(JSONB)
    body: Mapped[str] = mapped_column(default="", server_default="")
    categories: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")
    enabled: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Embedding(UserDefinedType):
    """pgvector가 있으면 vector, 없으면 real[]. 실제 타입은 마이그레이션이 정한다."""

    cache_ok = True

    def get_col_spec(self, **_):
        return "real[]"


class ContextEmbedding(Base):
    __tablename__ = "context_embeddings"
    __table_args__ = (UniqueConstraint("entry_id", "model"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("context_entries.id", ondelete="CASCADE"))
    model: Mapped[str]
    embedding: Mapped[list] = mapped_column(Embedding)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
