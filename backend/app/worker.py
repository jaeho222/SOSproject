"""분석 워커. 실행: python -m app.worker"""

import os
import signal
import socket
import threading
import time
from importlib.util import find_spec
from pathlib import Path

import structlog
from dotenv import load_dotenv
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.sql import func

from app import queue, repository
from app.config import BACKEND, Settings, get_settings
from app.db import SessionLocal
from app.models import ApprovalEvent, Job, LlmCall, Regeneration, Review, ReviewStage, Worker
from app.pipeline import Pipeline, Postponed, absolute_document
from s7_regenerate.regenerate import generate
from shared import llm

log = structlog.get_logger()


def capabilities(settings: Settings) -> dict[str, bool]:
    return {
        "detect": bool(os.getenv("GEMINI_API_KEY")),
        "judge": bool(os.getenv("ANTHROPIC_API_KEY")),
        "regenerate": bool(os.getenv("OPENAI_API_KEY")),
        "ocr": settings.ocr_enabled and find_spec("paddleocr") is not None,
    }


def announce(settings: Settings, sessions=SessionLocal) -> None:
    row = {"id": f"{socket.gethostname()}:{os.getpid()}", "capabilities": capabilities(settings)}
    with sessions() as s:
        s.execute(
            insert(Worker)
            .values(**row)
            .on_conflict_do_update(index_elements=["id"], set_={**row, "seen_at": func.now()})
        )
        s.commit()


def run_once(settings: Settings, sessions=SessionLocal) -> bool:
    """작업 하나를 집어 처리한다. 할 일이 없으면 False."""
    with sessions() as s:
        job = queue.claim_next(s, settings.lease_seconds)
    if job is None:
        return False
    bound = log.bind(job_id=job.id, review_id=str(job.review_id), attempt=job.attempts)

    def before(stage: str) -> None:
        with sessions() as s:
            if repository.spent_today(s) >= settings.daily_budget_usd:
                raise llm.BudgetExceeded("오늘 쓸 수 있는 분석 예산을 다 썼어요. 내일 이 단계부터 다시 분석해 주세요")

    def after(record: dict) -> None:
        with sessions() as s:
            s.add(LlmCall(review_id=job.review_id, **record))
            s.commit()
        bound.info("llm_call", **record)

    # 탐지 한 번이 몇 분 걸리기도 해서, 일하는 동안 따로 lease를 늘린다
    stop = threading.Event()

    def keep_alive() -> None:
        while not stop.wait(settings.lease_seconds / 4):
            try:
                announce(settings, sessions)
                with sessions() as s:
                    if not queue.heartbeat(s, job.id, job.attempts, settings.lease_seconds):
                        return
            except Exception:
                bound.warning("heartbeat_failed", exc_info=True)

    threading.Thread(target=keep_alive, daemon=True).start()
    try:
        with llm.observe(before, after):
            if job.regeneration_id:
                regenerate(job, settings, sessions)
            else:
                Pipeline(job, settings, sessions).run()
    except Postponed as stage:
        with sessions() as s:
            tries = s.get(ReviewStage, (job.review_id, str(stage))).attempts
            queue.release(queue.lock_owned(s, job.id, job.attempts), settings.retry_seconds * 2**tries)
            s.commit()
        bound.info("postponed", stage=str(stage))
    except queue.LostLease:
        bound.warning("lost_lease")
    except Exception:
        # 단계 밖의 오류(DB 끊김 등). lease가 끝나면 다시 집어 이어서 한다.
        bound.exception("job_crashed")
    finally:
        stop.set()
    return True


def regenerate(job: Job, settings: Settings, sessions=SessionLocal) -> None:
    root = Path(settings.storage_dir)
    with sessions() as s:
        row = s.get(Regeneration, job.regeneration_id)
        row.status = "running"
        s.commit()
        document = absolute_document(s.get(ReviewStage, (job.review_id, "preprocess")).output, root)
    try:
        image, info = generate(Path(document["pages"][0]["original_image"]), row.fixes)
        file = Path("regenerated") / f"{row.id}.jpg"
        (root / file).parent.mkdir(parents=True, exist_ok=True)
        (root / file).write_bytes(image)
        values = {"status": "done", "file": str(file), "info": info}
    except Exception as error:
        log.exception("regenerate_failed", review_id=str(job.review_id))
        known = isinstance(error, llm.LlmError)
        values = {"status": "failed", "error": str(error) if known else "이미지를 만들지 못했어요"}
    with sessions() as s:
        owned = queue.lock_owned(s, job.id, job.attempts)
        fresh = s.get(Regeneration, row.id)
        for name, value in values.items():
            setattr(fresh, name, value)
        owned.status, owned.lease_until = values["status"], None
        if values["status"] == "done":
            review = s.get(Review, job.review_id)
            s.add(ApprovalEvent(review_id=review.id, action="regenerated", actor=row.requested_by))
        s.commit()


def main() -> None:
    load_dotenv(BACKEND.parent / ".env")  # 도커 없이 띄울 때 모델 키를 읽는다
    settings = get_settings()
    stopping = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stopping.set())
    log.info("worker_started", **capabilities(settings), embedder=settings.embedder)
    announced = 0.0
    while not stopping.is_set():
        if time.monotonic() - announced > 20:
            announce(settings)
            announced = time.monotonic()
        if not run_once(settings):
            stopping.wait(settings.poll_seconds)


if __name__ == "__main__":
    main()
