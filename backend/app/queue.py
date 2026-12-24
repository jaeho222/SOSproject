"""PostgreSQL을 작업 큐로 쓴다.

- SKIP LOCKED: 워커가 여러 대여도 같은 작업을 동시에 집지 않는다.
- lease: 워커가 죽으면 lease가 끝난 뒤 다른 워커가 이어받는다. 끝난 단계는 review_stages에 남아 있다.
- attempts는 펜싱 토큰이다. 늦게 살아난 옛 워커는 lock_owned()에서 걸려 결과를 덮어쓰지 못한다.
"""

from datetime import timedelta

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.models import Job


class LostLease(Exception):
    """작업의 소유권이 다른 워커로 넘어갔다."""


def claim_next(session: Session, lease_seconds: int) -> Job | None:
    expired = and_(Job.status == "running", Job.lease_until < func.now())
    job = session.scalar(
        select(Job)
        .where(or_(and_(Job.status == "queued", Job.run_after <= func.now()), expired))
        .order_by(Job.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job:
        job.status = "running"
        job.attempts += 1
        job.lease_until = func.now() + timedelta(seconds=lease_seconds)
    session.commit()
    if job:
        session.refresh(job)
    return job


def _owned(job_id: int, attempt: int):
    return and_(Job.id == job_id, Job.status == "running", Job.attempts == attempt)


def heartbeat(session: Session, job_id: int, attempt: int, lease_seconds: int) -> bool:
    result = session.execute(
        update(Job).where(_owned(job_id, attempt)).values(lease_until=func.now() + timedelta(seconds=lease_seconds))
    )
    session.commit()
    return result.rowcount == 1


def lock_owned(session: Session, job_id: int, attempt: int) -> Job:
    """결과를 쓰기 직전에 소유권을 잠그고 확인한다. 커밋은 호출한 쪽이 한다."""
    job = session.scalar(select(Job).where(_owned(job_id, attempt)).with_for_update())
    if job is None:
        raise LostLease
    return job


def release(job: Job, delay_seconds: float) -> None:
    """잠시 뒤 이어서 하도록 큐에 돌려놓는다."""
    job.status, job.lease_until = "queued", None
    job.run_after = func.now() + timedelta(seconds=delay_seconds)
