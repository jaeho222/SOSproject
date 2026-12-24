import shutil
import uuid
from datetime import date, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import repository
from app.config import Settings, get_settings
from app.db import get_session
from app.models import ApprovalEvent, Job, Regeneration, Review
from app.schemas import (
    ActorIn,
    CalendarDay,
    CheckIn,
    ContextSummary,
    DecisionIn,
    Evidence,
    OpsSummary,
    RegenerationOut,
    RerunIn,
    ReviewCreated,
    ReviewDetail,
    ReviewList,
    ServerStatus,
)
from s1_input.files import UploadError, save_upload
from s4_retrieve.retriever import retrieve
from s5_judge.verify import CHANNELS
from s6_approval.service import DecisionError, decide
from s7_regenerate.regenerate import fixes_from_verdict

app = FastAPI(title="SOS API", version="2.0.0")

Db = Annotated[Session, Depends(get_session)]
Config = Annotated[Settings, Depends(get_settings)]


def _get(session: Session, review_id: uuid.UUID, *, lock: bool = False) -> Review:
    review = session.get(Review, review_id, with_for_update=lock)
    if review is None:
        raise HTTPException(404, "문서를 찾을 수 없어요.")
    return review


def _short(value: str, name: str, limit: int) -> str:
    value = value.strip()
    if not value:
        raise HTTPException(422, f"{name} 칸을 채워 주세요.")
    if len(value) > limit:
        raise HTTPException(422, f"{name}은(는) {limit}자까지 쓸 수 있어요.")
    return value


@app.get("/api/health")
def health(session: Db) -> dict[str, str]:
    session.execute(text("select 1"))
    return {"status": "ok"}


@app.get("/api/status")
def get_status(session: Db) -> ServerStatus:
    return repository.server_status(session)


# ---- 문서 ----------------------------------------------------------------


@app.get("/api/reviews")
def list_reviews(session: Db, view: Literal["todo", "working", "done"] | None = None) -> ReviewList:
    return repository.list_reviews(session, view)


@app.post("/api/reviews", status_code=202)
def create_review(
    session: Db,
    settings: Config,
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form()],
    requester: Annotated[str, Form()],
    text: Annotated[str, Form(max_length=2000)] = "",
    post_date: Annotated[str, Form()] = "",
    channel: Annotated[str, Form()] = "",
    target_country: Annotated[str, Form(pattern="^[A-Za-z]{2}$")] = "KR",
    parent_id: Annotated[uuid.UUID | None, Form()] = None,
) -> ReviewCreated:
    title, requester = _short(title, "제목", 80), _short(requester, "올리는 사람", 40)
    if channel and channel not in CHANNELS:
        raise HTTPException(422, "채널은 목록에서 골라 주세요.")
    try:
        when = date.fromisoformat(post_date) if post_date else None
    except ValueError:
        raise HTTPException(422, "게시일을 YYYY-MM-DD 형식의 실제 날짜로 적어 주세요.") from None
    review = Review(
        id=uuid.uuid4(),
        title=title,
        requester=requester,
        file_name=(file.filename or "").replace("\\", "/").split("/")[-1][:120],
        copy_text=text.strip(),
        post_date=when,
        channel=channel or None,
        target_country=target_country.upper(),
    )
    if parent_id:
        _attach_to_parent(session, review, parent_id)
    folder = settings.storage_dir / str(review.id)
    try:
        save_upload(review.file_name, file.file, folder)
        return _submit(session, review)
    except UploadError as error:
        raise HTTPException(error.status, str(error)) from error
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def _attach_to_parent(session: Session, review: Review, parent_id: uuid.UUID) -> None:
    parent = _get(session, parent_id)
    if parent.status != "revision_requested":
        raise HTTPException(409, "수정 요청을 받은 문서만 다시 올릴 수 있어요.")
    review.parent_id, review.revision = parent.id, parent.revision + 1


def _submit(session: Session, review: Review) -> ReviewCreated:
    try:
        repository.create_review(session, review)
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(409, "이 문서의 다음 수정본이 이미 올라와 있어요.") from error
    session.refresh(review)
    return ReviewCreated.model_validate(review, from_attributes=True)


@app.get("/api/reviews/{review_id}")
def get_review(review_id: uuid.UUID, session: Db) -> ReviewDetail:
    return repository.detail(session, _get(session, review_id))


@app.get("/api/reviews/{review_id}/pages/{page}", response_class=FileResponse)
def get_page(
    review_id: uuid.UUID, page: int, session: Db, settings: Config, size: Literal["full", "thumb"] = "full"
) -> FileResponse:
    path = repository.page_file(session, settings.storage_dir, _get(session, review_id), page, size == "thumb")
    if path is None or not path.is_file():
        raise HTTPException(404, "검사한 이미지를 찾을 수 없어요.")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=3600"})


@app.post("/api/reviews/{review_id}/rerun", status_code=202)
def rerun(review_id: uuid.UUID, body: RerunIn, session: Db) -> ReviewCreated:
    """고른 단계부터 다시 분석한다. 앞 단계의 결과는 그대로 쓴다."""
    review = _get(session, review_id, lock=True)
    if review.status not in ("pending", "failed"):
        raise HTTPException(409, "결재가 끝났거나 분석 중인 문서는 다시 분석할 수 없어요.")
    if review.status == "failed" and body.stage != "preprocess":
        raise HTTPException(409, "파일을 읽지 못한 문서예요. 전처리부터 다시 해 주세요.")
    repository.reset_from(session, review, body.stage)
    review.status = "analyzing"
    session.add(ApprovalEvent(review_id=review.id, action="rerun_requested", actor=body.actor, comment=body.stage))
    session.add(Job(review_id=review.id))
    session.commit()
    return ReviewCreated.model_validate(review, from_attributes=True)


@app.post("/api/reviews/{review_id}/decision")
def make_decision(review_id: uuid.UUID, body: DecisionIn, session: Db) -> ReviewDetail:
    try:
        review = decide(session, review_id, body.action, body.reviewer, body.comment, body.analysis_no)
    except DecisionError as error:
        raise HTTPException(error.status, str(error)) from error
    return repository.detail(session, review)


# ---- ⑦ 수정안 이미지 -------------------------------------------------------


@app.post("/api/reviews/{review_id}/regenerations", status_code=202)
def create_regeneration(review_id: uuid.UUID, body: ActorIn, session: Db, settings: Config) -> RegenerationOut:
    review = _get(session, review_id, lock=True)  # 동시에 눌러도 횟수 상한을 넘지 않게 잠근다
    fixes = fixes_from_verdict(review.verdict or {})
    if not fixes:
        raise HTTPException(422, "수정 제안이 없어 이미지를 다시 만들 수 없어요.")
    if repository.detail(session, review).pages != 1:
        raise HTTPException(422, "한 장짜리 이미지만 다시 만들 수 있어요.")
    if not repository.server_status(session).regenerate:
        raise HTTPException(503, "워커가 꺼져 있거나 OPENAI_API_KEY가 없어 이미지를 만들 수 없어요.")
    made = session.scalars(select(Regeneration).where(Regeneration.review_id == review.id)).all()
    if any(r.status in ("queued", "running") for r in made):
        raise HTTPException(409, "이미 이미지를 만들고 있어요.")
    if sum(r.status == "done" for r in made) >= settings.max_regenerations:
        raise HTTPException(429, f"문서 하나에 {settings.max_regenerations}번까지 만들 수 있어요.")
    regeneration = Regeneration(review_id=review.id, fixes=fixes, requested_by=body.actor)
    session.add(regeneration)
    session.flush()
    session.add(Job(review_id=review.id, regeneration_id=regeneration.id))
    session.commit()
    session.refresh(regeneration)
    return RegenerationOut.model_validate(regeneration, from_attributes=True)


def _generated(session: Session, settings: Settings, regeneration_id: uuid.UUID) -> tuple[Regeneration, str]:
    regeneration = session.get(Regeneration, regeneration_id)
    if regeneration is None or not regeneration.file or not (settings.storage_dir / regeneration.file).is_file():
        raise HTTPException(404, "만든 이미지를 찾을 수 없어요.")
    return regeneration, regeneration.file


@app.get("/api/regenerations/{regeneration_id}/image", response_class=FileResponse)
def get_regeneration_image(regeneration_id: uuid.UUID, session: Db, settings: Config) -> FileResponse:
    _, file = _generated(session, settings, regeneration_id)
    return FileResponse(settings.storage_dir / file, headers={"Cache-Control": "private, max-age=3600"})


@app.post("/api/regenerations/{regeneration_id}/review", status_code=202)
def submit_regeneration(regeneration_id: uuid.UUID, body: ActorIn, session: Db, settings: Config) -> ReviewCreated:
    """만든 이미지를 다음 판으로 올려 처음부터 다시 검사한다. 모델이 고친 그림에도 새 문제가 있을 수 있다."""
    regeneration, file = _generated(session, settings, regeneration_id)
    parent = _get(session, regeneration.review_id)
    review = Review(
        id=uuid.uuid4(),
        title=parent.title,
        requester=_short(body.actor, "올리는 사람", 40),
        file_name=f"수정안-{parent.no}.jpg",
        copy_text=parent.copy_text,
        post_date=parent.post_date,
        channel=parent.channel,
        target_country=parent.target_country,
    )
    _attach_to_parent(session, review, parent.id)
    folder = settings.storage_dir / str(review.id)
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(settings.storage_dir / file, folder / "source.jpg")
    try:
        return _submit(session, review)
    except HTTPException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


# ---- 맥락 DB와 운영 ---------------------------------------------------------


@app.get("/api/calendar")
def get_calendar(session: Db) -> list[CalendarDay]:
    return repository.upcoming_days(session, datetime.now(ZoneInfo("Asia/Seoul")).date())


@app.get("/api/context")
def get_context(session: Db) -> ContextSummary:
    return repository.context_summary(session)


@app.post("/api/context/check")
def check_text(body: CheckIn, session: Db) -> list[Evidence]:
    """모델을 부르지 않고 문구와 날짜만 표현 사전, 관련 사례, 기념일과 맞춰 본다."""
    return [Evidence(**e) for e in retrieve(session, body.model_dump(), None)["evidence"]]


@app.get("/api/ops")
def get_ops(session: Db, settings: Config) -> OpsSummary:
    return repository.ops_summary(session, settings.daily_budget_usd)
