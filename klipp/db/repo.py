"""Små repository-funksjoner rundt Job og Clip."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from db.models import AuthSession, Clip, ClipStatus, Job, JobStatus, MinuteTopup, User, utcnow


def new_job_id() -> str:
    return uuid.uuid4().hex


def create_job(session: Session, **fields: Any) -> Job:
    job = Job(id=fields.pop("id", None) or new_job_id(), **fields)
    session.add(job)
    session.flush()
    return job


def get_job(session: Session, job_id: str, *, with_clips: bool = False) -> Job | None:
    stmt = select(Job).where(Job.id == job_id)
    if with_clips:
        stmt = stmt.options(selectinload(Job.clips))
    return session.execute(stmt).scalar_one_or_none()


def update_job(session: Session, job_id: str, **fields: Any) -> None:
    job = session.get(Job, job_id)
    if job is None:
        return
    for key, value in fields.items():
        setattr(job, key, value)
    if fields.get("status") in JobStatus.TERMINAL and job.finished_at is None:
        job.finished_at = utcnow()


def replace_clips(
    session: Session, job_id: str, moments: Iterable[dict[str, Any]], style: str
) -> list[Clip]:
    """Upsert klipp per (job_id, index). Klipp med høyere indeks enn nye fjernes.

    Idempotent: å kjøre utvalgssteget på nytt dupliserer ikke klipp.
    """
    existing = {
        c.index: c for c in session.execute(select(Clip).where(Clip.job_id == job_id)).scalars()
    }
    result: list[Clip] = []
    seen: set[int] = set()
    for index, m in enumerate(moments, start=1):
        seen.add(index)
        clip = existing.get(index)
        if clip is None:
            clip = Clip(job_id=job_id, index=index)
            session.add(clip)
        changed = clip.start != m["start"] or clip.end != m["end"]
        clip.start = m["start"]
        clip.end = m["end"]
        clip.title = m["title"]
        clip.hook = m["hook"]
        clip.reason = m.get("reason", "")
        clip.score = m["score"]
        if clip.subtitle_style is None or changed:
            clip.subtitle_style = style
        if changed:
            clip.status = ClipStatus.PENDING
        result.append(clip)
    for index, clip in existing.items():
        if index not in seen:
            session.delete(clip)
    session.flush()
    return result


def get_clip(session: Session, job_id: str, index: int) -> Clip | None:
    return session.execute(
        select(Clip).where(Clip.job_id == job_id, Clip.index == index)
    ).scalar_one_or_none()


def update_clip(session: Session, job_id: str, index: int, **fields: Any) -> None:
    clip = get_clip(session, job_id, index)
    if clip is None:
        return
    for key, value in fields.items():
        setattr(clip, key, value)


def jobs_created_before(session: Session, cutoff: datetime) -> Sequence[Job]:
    return (
        session.execute(select(Job).where(Job.created_at < cutoff, Job.status != JobStatus.EXPIRED))
        .scalars()
        .all()
    )


# --- Brukere, økter og forbruk ----------------------------------------------


def month_start(now: datetime | None = None) -> datetime:
    now = now or utcnow()
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def get_user_by_email(session: Session, email: str) -> User | None:
    return session.execute(select(User).where(User.email == email)).scalar_one_or_none()


def get_user_by_customer(session: Session, customer_id: str) -> User | None:
    return session.execute(
        select(User).where(User.stripe_customer_id == customer_id)
    ).scalar_one_or_none()


def create_session(session: Session, user_id: int, token_hash: str, days: int) -> AuthSession:
    auth = AuthSession(
        token_hash=token_hash, user_id=user_id, expires_at=utcnow() + timedelta(days=days)
    )
    session.add(auth)
    session.flush()
    return auth


def user_for_session(session: Session, token_hash: str) -> User | None:
    auth = session.get(AuthSession, token_hash)
    if auth is None:
        return None
    expires = auth.expires_at if auth.expires_at.tzinfo else auth.expires_at.replace(tzinfo=UTC)
    if expires < utcnow():
        session.delete(auth)
        return None
    return session.get(User, auth.user_id)


def delete_session(session: Session, token_hash: str) -> None:
    session.execute(delete(AuthSession).where(AuthSession.token_hash == token_hash))


def delete_user_sessions(session: Session, user_id: int) -> None:
    session.execute(delete(AuthSession).where(AuthSession.user_id == user_id))


def delete_user_topups(session: Session, user_id: int) -> None:
    session.execute(delete(MinuteTopup).where(MinuteTopup.user_id == user_id))


def delete_expired_sessions(session: Session) -> int:
    result = session.execute(delete(AuthSession).where(AuthSession.expires_at < utcnow()))
    return int(getattr(result, "rowcount", 0) or 0)


def _counted_jobs(user_id: int, since: datetime) -> Any:
    return (
        Job.user_id == user_id,
        Job.created_at >= since,
        Job.status != JobStatus.FAILED,
    )


def used_seconds(
    session: Session, user_id: int, *, exclude_job: str | None = None, now: datetime | None = None
) -> float:
    """Sekunder video brukt denne kalendermåneden. Mislykkede jobber teller ikke."""
    stmt = select(func.coalesce(func.sum(Job.duration_seconds), 0.0)).where(
        *_counted_jobs(user_id, month_start(now))
    )
    if exclude_job:
        stmt = stmt.where(Job.id != exclude_job)
    return float(session.execute(stmt).scalar_one())


def topup_minutes(session: Session, user_id: int, *, now: datetime | None = None) -> int:
    """Ekstraminutter kjøpt denne kalendermåneden."""
    stmt = select(func.coalesce(func.sum(MinuteTopup.minutes), 0)).where(
        MinuteTopup.user_id == user_id, MinuteTopup.created_at >= month_start(now)
    )
    return int(session.execute(stmt).scalar_one())


def add_topup(session: Session, user_id: int, minutes: int, stripe_session_id: str) -> bool:
    """Registrerer et kjøp. False hvis Stripe-økten allerede er registrert."""
    exists = session.execute(
        select(MinuteTopup.id).where(MinuteTopup.stripe_session_id == stripe_session_id)
    ).first()
    if exists:
        return False
    session.add(MinuteTopup(user_id=user_id, minutes=minutes, stripe_session_id=stripe_session_id))
    session.flush()
    return True


def active_jobs(session: Session, user_id: int) -> int:
    stmt = select(func.count()).where(
        Job.user_id == user_id, Job.status.in_([JobStatus.QUEUED, JobStatus.RUNNING])
    )
    return int(session.execute(stmt).scalar_one())


def jobs_for_user(session: Session, user_id: int, limit: int = 50) -> Sequence[Job]:
    return (
        session.execute(
            select(Job)
            .where(Job.user_id == user_id)
            .order_by(Job.created_at.desc())
            .limit(limit)
            .options(selectinload(Job.clips))
        )
        .scalars()
        .all()
    )
