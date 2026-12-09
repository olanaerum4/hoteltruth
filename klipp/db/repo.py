"""Små repository-funksjoner rundt Job og Clip."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from db.models import AuthSession, Clip, ClipStatus, Job, JobStatus, MinuteTopup, Plan, User, utcnow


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


def add_months(when: datetime, months: int) -> datetime:
    """Samme dag og klokkeslett `months` måneder senere (eller tidligere), avkortet til månedens siste dag."""
    index = when.year * 12 + when.month - 1 + months
    year, month = divmod(index, 12)
    month += 1
    next_first = datetime(year + month // 12, month % 12 + 1, 1, tzinfo=when.tzinfo)
    last_day = (next_first - timedelta(days=1)).day
    return when.replace(year=year, month=month, day=min(when.day, last_day))


def _aware(when: datetime) -> datetime:
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def period_start(now: datetime, anchor: datetime | None = None) -> datetime:
    """Starten på planperioden som `now` ligger i.

    Perioden går fra en ankerdato og én måned fram: for betalte planer fornyelsesdatoen i Stripe,
    ellers den 1. i måneden.
    """
    if anchor is None:
        return month_start(now)
    anchor = _aware(anchor)
    months = (now.year - anchor.year) * 12 + now.month - anchor.month
    start = add_months(anchor, months)
    while start > now:
        months -= 1
        start = add_months(anchor, months)
    while add_months(anchor, months + 1) <= now:
        months += 1
        start = add_months(anchor, months)
    return start


@dataclass
class Balance:
    """Minuttene en bruker har igjen: planens kvote for perioden, pluss kjøpte minutter som ikke er utløpt.

    Hvert kjøp varer én måned fra kjøpsdatoen. Planens minutter brukes først, så kjøpene,
    det som utløper først først.
    """

    plan_seconds: float
    plan_seconds_left: float
    period_start: datetime
    topups: list[tuple[datetime, float, float]] = field(
        default_factory=list
    )  # (utløper, kjøpt, igjen)

    @property
    def extra_seconds(self) -> float:
        return sum(bought for _, bought, _ in self.topups)

    @property
    def extra_seconds_left(self) -> float:
        return sum(left for _, _, left in self.topups)

    @property
    def total_seconds(self) -> float:
        return self.plan_seconds + self.extra_seconds

    @property
    def seconds_left(self) -> float:
        return self.plan_seconds_left + self.extra_seconds_left

    @property
    def used_seconds(self) -> float:
        return self.total_seconds - self.seconds_left

    @property
    def extra_expires_at(self) -> datetime | None:
        """Når de neste kjøpte minuttene som ikke er brukt opp, utløper."""
        return min((exp for exp, _, left in self.topups if left > 0), default=None)


def balance(
    session: Session,
    user_id: int,
    monthly_minutes: float,
    *,
    anchor: datetime | None = None,
    exclude_job: str | None = None,
    now: datetime | None = None,
) -> Balance:
    """Regner ut hva som er igjen ved å fordele jobbene, i rekkefølge, på planperioder og kjøp.

    Mislykkede jobber teller ikke. Planens kvote gjelder per periode, så en jobb i forrige periode
    bruker forrige periodes minutter før den tar av et kjøp som fortsatt gjelder.
    """
    now = now or utcnow()
    plan = monthly_minutes * 60
    current = period_start(now, anchor)
    cutoff = add_months(now, -1)
    rows = session.execute(
        select(MinuteTopup.created_at, MinuteTopup.minutes)
        .where(MinuteTopup.user_id == user_id, MinuteTopup.created_at > cutoff)
        .order_by(MinuteTopup.created_at)
    ).all()
    # [kjøpt, utløper, kjøpt sekunder, igjen]
    topups = [[_aware(at), add_months(_aware(at), 1), m * 60.0, m * 60.0] for at, m in rows]
    since = min([current, *(t[0] for t in topups)])
    stmt = (
        select(Job.created_at, Job.duration_seconds)
        .where(*_counted_jobs(user_id, since))
        .order_by(Job.created_at)
    )
    if exclude_job:
        stmt = stmt.where(Job.id != exclude_job)
    used_in: dict[datetime, float] = {}
    for created, duration in session.execute(stmt).all():
        created = _aware(created)
        need = float(duration or 0)
        start = period_start(created, anchor)
        take = min(need, max(0.0, plan - used_in.get(start, 0.0)))
        used_in[start] = used_in.get(start, 0.0) + take
        need -= take
        for t in sorted(topups, key=lambda t: t[1]):
            if need <= 0:
                break
            if t[0] <= created < t[1] and t[3] > 0:
                take = min(need, t[3])
                t[3] -= take
                need -= take
        if need > 0 and start == current:
            used_in[start] += need  # over kvoten (f.eks. en jobb som ble lengre enn ventet)
    return Balance(
        plan_seconds=plan,
        plan_seconds_left=max(0.0, plan - used_in.get(current, 0.0)),
        period_start=current,
        topups=[(t[1], t[2], t[3]) for t in topups if t[1] > now],
    )


def user_balance(
    session: Session,
    user: User,
    monthly_minutes: float,
    *,
    exclude_job: str | None = None,
    now: datetime | None = None,
) -> Balance:
    """Betalte planer følger fornyelsesdatoen i Stripe. Gratisplanen følger kalendermåneden."""
    anchor = user.current_period_end if user.plan != Plan.FREE else None
    return balance(
        session, user.id, monthly_minutes, anchor=anchor, exclude_job=exclude_job, now=now
    )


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
