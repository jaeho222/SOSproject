from __future__ import annotations

import uuid
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import (
    STAGE_KEYS,
    ApprovalEvent,
    ContextEntry,
    Job,
    LlmCall,
    Regeneration,
    Review,
    ReviewStage,
    Worker,
)
from app.pipeline import DOWNSTREAM
from app.schemas import (
    CalendarDay,
    CaseCard,
    ContextSummary,
    EventOut,
    Evidence,
    Finding,
    OpsStage,
    OpsSummary,
    PageOut,
    RegenerationOut,
    ReviewDetail,
    ReviewList,
    ReviewRow,
    ServerStatus,
    StageOut,
    VersionOut,
)
from s4_retrieve.retriever import near

VIEWS = {
    "todo": ("pending",),
    "working": ("analyzing", "failed"),
    "done": ("approved", "rejected", "revision_requested"),
}
WORKER_TIMEOUT = timedelta(seconds=60)


# ---- 만들기 ---------------------------------------------------------------


def create_review(session: Session, review: Review, *, enqueue: bool = True) -> Review:
    """문서와 빈 단계, 분석 작업을 한꺼번에 만든다. 커밋은 호출한 쪽이 한다."""
    review.id = review.id or uuid.uuid4()
    session.add(review)
    session.flush()
    session.add_all(ReviewStage(review_id=review.id, key=k) for k in STAGE_KEYS)
    action = "submitted" if review.parent_id is None else "resubmitted"
    session.add(ApprovalEvent(review_id=review.id, action=action, actor=review.requester, comment=review.file_name))
    if enqueue:
        session.add(Job(review_id=review.id))
    session.flush()
    return review


def reset_from(session: Session, review: Review, key: str) -> None:
    for stage in session.scalars(
        select(ReviewStage).where(ReviewStage.review_id == review.id, ReviewStage.key.in_(DOWNSTREAM[key]))
    ):
        # 끊긴 탐지를 이어 할 때는 끝난 쪽을 살린다. 끝까지 한 탐지를 다시 할 때는 partial이 비어 있다.
        stage.status, stage.attempts, stage.output = "pending", 0, None
        stage.error = stage.detail = stage.seconds = stage.started_at = stage.finished_at = None


# ---- 목록과 상세 -----------------------------------------------------------


def _row(review: Review, pages: int, first_stage: str | None = None) -> ReviewRow:
    findings = [Finding(**f) for f in (review.verdict or {}).get("findings", [])]
    return ReviewRow(
        id=review.id,
        no=review.no,
        title=review.title,
        requester=review.requester,
        file_name=review.file_name,
        post_date=review.post_date,
        channel=review.channel,
        revision=review.revision,
        is_sample=review.sample_key is not None,
        status=review.status,
        overall=(review.verdict or {}).get("overall"),
        findings=findings,
        pages=pages,
        running_stage=first_stage,
        created_at=review.created_at,
        updated_at=review.updated_at,
    )


def list_reviews(session: Session, view: str | None) -> ReviewList:
    counts = dict(session.execute(select(Review.status, func.count()).group_by(Review.status)).all())
    query = select(Review)
    if view in VIEWS:
        query = query.where(Review.status.in_(VIEWS[view]))
    # 결재할 문서는 게시일이 가까운 것부터, 나머지는 최근에 바뀐 것부터
    order = (Review.post_date.asc().nulls_last(), Review.no) if view == "todo" else (Review.updated_at.desc(),)
    rows = list(session.scalars(query.order_by(*order).limit(200)))
    stages: dict[uuid.UUID, dict[str, ReviewStage]] = {}
    for x in session.scalars(select(ReviewStage).where(ReviewStage.review_id.in_([r.id for r in rows]))):
        stages.setdefault(x.review_id, {})[x.key] = x
    items = []
    for r in rows:
        mine = stages.get(r.id, {})
        running = next((k for k in STAGE_KEYS if mine[k].status in ("running", "waiting", "pending")), None)
        items.append(_row(r, _page_count(mine), running if r.status == "analyzing" else None))
    return ReviewList(items=items, counts={v: sum(counts.get(x, 0) for x in xs) for v, xs in VIEWS.items()})


def _page_count(stages: dict[str, ReviewStage]) -> int:
    return len((stages["preprocess"].output or {}).get("pages", []))


def _versions(session: Session, review: Review) -> list[VersionOut]:
    """같은 문서의 1차, 2차, … 제출"""
    rows = session.execute(
        text(
            """WITH RECURSIVE up AS (
                 SELECT id, parent_id FROM reviews WHERE id = :id
                 UNION ALL SELECT r.id, r.parent_id FROM reviews r JOIN up ON r.id = up.parent_id
               ), chain AS (
                 SELECT r.id FROM reviews r JOIN up ON r.id = up.id WHERE up.parent_id IS NULL
                 UNION ALL SELECT r.id FROM reviews r JOIN chain ON r.parent_id = chain.id
               )
               SELECT r.id, r.no, r.revision, r.status, r.verdict->>'overall' AS overall
               FROM reviews r JOIN chain USING (id) ORDER BY r.revision"""
        ),
        {"id": review.id},
    )
    return [VersionOut(**r._mapping) for r in rows]


def detail(session: Session, review: Review) -> ReviewDetail:
    stages = {x.key: x for x in session.scalars(select(ReviewStage).where(ReviewStage.review_id == review.id))}
    pages = (stages["preprocess"].output or {}).get("pages", [])
    detect = stages["detect"].output or {}
    ocr = stages["ocr"].output or {}
    verdict = review.verdict or {}
    cited = {e["id"] for f in verdict.get("findings", []) for e in f["evidence"]}
    evidence = [
        Evidence(**{**e, "cited": e["id"] in cited}) for e in (stages["retrieve"].output or {}).get("evidence", [])
    ]
    events = session.scalars(
        select(ApprovalEvent).where(ApprovalEvent.review_id == review.id).order_by(ApprovalEvent.id)
    )
    regenerations = session.scalars(
        select(Regeneration).where(Regeneration.review_id == review.id).order_by(Regeneration.created_at)
    )
    return ReviewDetail(
        **_row(review, len(pages)).model_dump(),
        copy_text=review.copy_text,
        target_country=review.target_country,
        analysis_no=review.analysis_no,
        summary=verdict.get("approver_summary"),
        notes=verdict.get("notes", []),
        refused=verdict.get("refused", False),
        judge_model=verdict.get("model"),
        page_images=[
            PageOut(page=p["page_number"] - 1, width=p["model_size"][0], height=p["model_size"][1]) for p in pages
        ],
        ocr_texts=list(dict.fromkeys([*ocr.get("texts", []), *detect.get("ocr_texts", [])])),
        evidence=evidence,
        stages=[StageOut.model_validate(stages[k], from_attributes=True) for k in STAGE_KEYS],
        events=[EventOut.model_validate(e, from_attributes=True) for e in events],
        versions=_versions(session, review),
        regenerations=[RegenerationOut.model_validate(r, from_attributes=True) for r in regenerations],
    )


def page_file(session: Session, root: Path, review: Review, page: int, thumb: bool) -> Path | None:
    stage = session.get(ReviewStage, (review.id, "preprocess"))
    pages = (stage.output or {}).get("pages", [])
    if not 0 <= page < len(pages):
        return None
    if thumb:
        return root / str(review.id) / f"thumb_{page + 1:03d}.jpg"
    return root / pages[page]["model_image"]


# ---- 맥락 DB --------------------------------------------------------------


def upcoming_days(session: Session, today: date, days: int = 60) -> list[CalendarDay]:
    """앞으로 days일 안의 민감한 날과, 그 앞뒤 3일에 게시하려는 문서"""
    entries = session.scalars(select(ContextEntry).where(ContextEntry.kind == "calendar", ContextEntry.enabled))
    open_reviews = list(
        session.scalars(
            select(Review).where(Review.status.in_(("analyzing", "pending")), Review.post_date.is_not(None))
        )
    )
    out = []
    for e in entries:
        month, day = map(int, e.data["날짜"].split("-"))
        when = date(today.year, month, day)
        if when < today:
            when = date(today.year + 1, month, day)
        near_reviews = [r for r in open_reviews if near(e.data["날짜"], r.post_date)]
        if (when - today).days <= days or near_reviews:
            out.append(
                CalendarDay(
                    date=when,
                    name=e.data["이름"],
                    description=e.data.get("설명", ""),
                    source=e.data.get("출처", ""),
                    reviews=[{"id": r.id, "title": r.title, "post_date": r.post_date} for r in near_reviews],
                )
            )
    return sorted(out, key=lambda d: d.date)


def context_summary(session: Session) -> ContextSummary:
    entries = list(
        session.scalars(
            select(ContextEntry).where(ContextEntry.enabled, ContextEntry.kind != "example").order_by(ContextEntry.id)
        )
    )
    cases = [
        CaseCard(
            id=e.key,
            title=e.data["사례명"],
            issuer=e.data["발행주체"],
            categories=e.categories,
            element=e.data["문제요소"],
            description=e.data["설명"],
            result=e.data["결과"],
            date=e.data["날짜"],
            source=e.data["출처"],
            source_checked=e.data.get("출처확인"),
        )
        for e in entries
        if e.kind == "case"
    ]
    lexicon: dict[str, int] = {}
    for e in entries:
        if e.kind == "lexicon":
            for c in e.categories:
                lexicon[c] = lexicon.get(c, 0) + 1
    calendar = [
        {
            "date": e.data["날짜"],
            "name": e.data["이름"],
            "description": e.data["설명"],
            "source": e.data.get("출처", ""),
        }
        for e in entries
        if e.kind == "calendar"
    ]
    return ContextSummary(
        cases=sorted(cases, key=lambda c: c.date, reverse=True),
        # 표현 자체는 내보내지 않는다. 검수에 걸린 문서에서만 그 표현을 보여 준다.
        lexicon=dict(sorted(lexicon.items(), key=lambda kv: -kv[1])),
        lexicon_total=sum(e.kind == "lexicon" for e in entries),
        calendar=calendar,
        examples=session.scalar(select(func.count()).where(ContextEntry.kind == "example", ContextEntry.enabled)),
    )


# ---- 운영 ----------------------------------------------------------------


def spent_today(session: Session) -> float:
    return float(
        session.scalar(
            select(func.coalesce(func.sum(LlmCall.cost_usd), 0)).where(
                LlmCall.created_at >= func.date_trunc("day", func.now(), "Asia/Seoul")
            )
        )
    )


def server_status(session: Session) -> ServerStatus:
    worker = session.scalar(
        select(Worker).where(Worker.seen_at > func.now() - WORKER_TIMEOUT).order_by(Worker.seen_at.desc()).limit(1)
    )
    caps = worker.capabilities if worker else {}
    return ServerStatus(
        worker=worker is not None,
        detect=caps.get("detect", False),
        judge=caps.get("judge", False),
        regenerate=caps.get("regenerate", False),
        ocr=caps.get("ocr", False),
    )


def ops_summary(session: Session, budget: float) -> OpsSummary:
    p = func.percentile_cont
    rows = session.execute(
        select(
            LlmCall.stage,
            LlmCall.model,
            func.count().label("calls"),
            func.count(LlmCall.error).label("failures"),
            func.sum(LlmCall.input_tokens).label("input_tokens"),
            func.sum(LlmCall.output_tokens).label("output_tokens"),
            p(0.5).within_group(LlmCall.latency_ms).label("p50_ms"),
            p(0.95).within_group(LlmCall.latency_ms).label("p95_ms"),
            func.sum(LlmCall.cost_usd).label("cost_usd"),
        )
        .group_by(LlmCall.stage, LlmCall.model)
        .order_by(LlmCall.stage)
    )
    jobs = dict(session.execute(select(Job.status, func.count()).group_by(Job.status)).all())
    failed = session.execute(
        select(ReviewStage.key, func.count())
        .where(ReviewStage.status.in_(("failed", "degraded")))
        .group_by(ReviewStage.key)
    ).all()
    return OpsSummary(
        spent_today_usd=spent_today(session),
        daily_budget_usd=budget,
        jobs=jobs,
        incomplete_stages=dict(failed),
        stages=[OpsStage(**{**r._mapping, "p50_ms": round(r.p50_ms), "p95_ms": round(r.p95_ms)}) for r in rows],
        status=server_status(session),
    )
