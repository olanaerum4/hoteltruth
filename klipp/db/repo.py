"""Små repository-funksjoner rundt Job og Clip."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from db.models import Clip, ClipStatus, Job, JobStatus, utcnow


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
