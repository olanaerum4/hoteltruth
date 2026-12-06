"""Jobb-API: opprett, status, ny rendering og signerte nedlastinger."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from api.deps import DbDep, DispatcherDep, SettingsDep, UserDep, client_ip
from api.ratelimit import SlidingWindowRateLimiter
from api.schemas import (
    ClipOut,
    ClipTranscriptOut,
    EditIn,
    ErrorOut,
    JobOut,
    QuoteCardsOut,
    QuoteSlideOut,
    RerenderIn,
    WordOut,
)
from core import metrics
from core.accounts import allowed_seconds, plan_limits
from core.broll import CREDITS, provider_name
from core.config import Settings
from core.errors import InputValidationError
from core.ingest import save_stream, sniff_mime, upload_extension, validate_url
from core.logging import job_context
from core.probe import probe, validate_media
from core.render.cards import load_manifest
from core.render.timeline import Timeline, cuts_for_removed_words
from core.security import sanitize_filename, sign_key, verify_signature
from core.storage import LocalStorage, get_storage
from core.transcribe.base import Transcript, Word
from db import repo
from db.models import Clip, ClipStatus, Job, JobStatus, User

log = logging.getLogger("klipp.api")
MEDIA_TYPES = {
    ".mp4": "video/mp4",
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".pdf": "application/pdf",
    ".zip": "application/zip",
}
router = APIRouter(prefix="/api")


def _signed_url(
    settings: Settings, key: str | None, *, download_name: str | None = None
) -> str | None:
    if not key:
        return None
    params = sign_key(settings.secret_key.get_secret_value(), key, settings.signed_url_ttl_seconds)
    if download_name:
        params["dl"] = download_name
    return "/api/files?" + urlencode(params)


def _quote_cards(job: Job, settings: Settings) -> QuoteCardsOut | None:
    """Sitatkortene fra `cards/cards.json`, når jobben er ferdig og kortene finnes."""
    if job.status != JobStatus.SUCCEEDED or not settings.quote_cards:
        return None
    storage = get_storage(settings)
    slides = load_manifest(storage.path(f"jobs/{job.id}"))
    if not slides:
        return None
    base = f"jobs/{job.id}/cards"

    def url(name: str, dl: str | None = None) -> str:
        signed = _signed_url(settings, f"{base}/{name}", download_name=dl)
        assert signed is not None
        return signed

    return QuoteCardsOut(
        slides=[
            QuoteSlideOut(
                kind=sl.kind,
                clip=sl.clip,
                quote=sl.quote,
                image_url=url(sl.file),
                download_url=url(sl.file, f"snipt-{n:02d}-{sl.kind}.png"),
            )
            for n, sl in enumerate(slides, start=1)
        ],
        pdf_url=url("carousel.pdf", "snipt-carousel.pdf"),
        zip_url=url("carousel.zip", "snipt-carousel.zip"),
    )


def serialize_job(job: Job, settings: Settings) -> JobOut:
    clips: list[ClipOut] = []
    for c in job.clips:
        ready = c.status == ClipStatus.READY
        clips.append(
            ClipOut(
                index=c.index,
                title=c.title,
                hook=c.hook,
                reason=c.reason,
                score=c.score,
                start=c.start,
                end=c.end,
                duration=c.duration,
                subtitle_style=c.subtitle_style,
                status=c.status,
                width=c.width,
                height=c.height,
                video_url=_signed_url(settings, c.video_key) if ready else None,
                thumbnail_url=_signed_url(settings, c.thumb_key) if ready else None,
                download_url=_signed_url(
                    settings, c.video_key, download_name=f"snipt-{c.index:02d}.mp4"
                )
                if ready
                else None,
                error=c.error_message,
                edited=bool(c.cut_list),
            )
        )
    error = (
        ErrorOut(code=job.error_code, message=job.error_message or "") if job.error_code else None
    )
    return JobOut(
        id=job.id,
        status=job.status,
        step=job.step,
        progress=round(job.progress, 3),
        source_type=job.source_type,
        source=job.source_url or job.original_filename,
        title=job.title,
        duration_seconds=job.duration_seconds,
        subtitle_style=job.subtitle_style,
        visual_mode=bool(job.visual_mode),
        created_at=job.created_at,
        finished_at=job.finished_at,
        error=error,
        clips=clips,
        quote_cards=_quote_cards(job, settings),
    )


def _parse_bool(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "on", "yes", "ja"}


@router.post("/jobs", status_code=202, response_model=JobOut)
async def create_job(
    request: Request,
    settings: SettingsDep,
    db: DbDep,
    dispatcher: DispatcherDep,
    user: UserDep,
    url: Annotated[str | None, Form()] = None,
    file: UploadFile | None = None,
    rights_confirmed: Annotated[str | None, Form()] = None,
    subtitle_style: Annotated[str | None, Form()] = None,
    visual_mode: Annotated[str | None, Form()] = None,
) -> JobOut:
    max_seconds = settings.max_video_seconds
    if settings.accounts_enabled:
        max_seconds = _check_quota(db, user, settings, visual=_parse_bool(visual_mode))
    if not _parse_bool(rights_confirmed):
        raise InputValidationError(
            "rettigheter ikke bekreftet",
            user_message="Please confirm that you have the rights to use this video.",
        )
    has_file = file is not None and bool(file.filename)
    if bool(url and url.strip()) == has_file:
        raise InputValidationError("url xor fil", user_message="Provide either a link or a file.")
    style = subtitle_style or settings.default_subtitle_style
    if style not in {"bold", "clean", "karaoke"}:
        raise InputValidationError("ugyldig stil", user_message="Unknown caption style.")
    visual = _parse_bool(visual_mode)
    if visual and not settings.visual_mode_available:
        raise InputValidationError(
            "visuell modus ikke tilgjengelig", user_message="Visual mode is not available."
        )

    limiter: SlidingWindowRateLimiter = request.app.state.rate_limiter
    ip = client_ip(request)
    retry_after = limiter.hit(ip)
    if retry_after is not None:
        return JSONResponse(  # type: ignore[return-value]
            status_code=429,
            headers={"Retry-After": str(int(retry_after) + 1)},
            content={
                "error": {
                    "code": "rate_limited",
                    "message": "Too many jobs. Please try again later.",
                }
            },
        )

    storage = get_storage(settings)
    job_id = repo.new_job_id()
    with job_context(job_id):
        if has_file:
            assert file is not None
            await _save_upload(file, storage, job_id, settings, max_seconds=max_seconds)
            source_type, source_url = "upload", None
            original = sanitize_filename(file.filename or "video")
        else:
            assert url is not None
            source_url = await run_in_threadpool(validate_url, url)
            source_type, original = "url", None

        job = repo.create_job(
            db,
            id=job_id,
            source_type=source_type,
            source_url=source_url,
            original_filename=original,
            subtitle_style=style,
            client_ip=ip,
            rights_confirmed=True,
            visual_mode=visual,
            user_id=user.id if user is not None else None,
        )
        db.commit()
        metrics.JOBS_CREATED.labels(source=source_type).inc()
        log.info("job created", extra={"source_type": source_type})
        dispatcher.process_job(job_id)
        db.refresh(job)
        return serialize_job(job, settings)


async def _save_upload(
    file: UploadFile,
    storage: LocalStorage,
    job_id: str,
    settings: Settings,
    *,
    max_seconds: float | None = None,
) -> None:
    head = await file.read(8192)
    await file.seek(0)
    mime = sniff_mime(head)
    ext = upload_extension(file.filename, mime or "")
    job_dir = storage.job_dir(job_id)
    dest = job_dir / f"source{ext}"

    async def chunks() -> AsyncIterator[bytes]:
        while chunk := await file.read(1024 * 1024):
            yield chunk

    try:
        await save_stream(chunks(), dest, settings.max_upload_bytes)
        info = await run_in_threadpool(probe, dest)
        limit = settings.max_video_seconds if max_seconds is None else max_seconds
        if limit < settings.max_video_seconds and info.duration > limit:
            raise InputValidationError(
                "over kvoten",
                user_message=f"This video is {info.duration / 60:.0f} minutes, but you can use "
                f"at most {limit / 60:.0f} minutes right now. Upgrade or try a shorter video.",
            )
        validate_media(info, min_seconds=settings.min_video_seconds, max_seconds=limit)
    except BaseException:
        storage.delete_job(job_id)
        raise


MAX_ACTIVE_JOBS = {"free": 1, "pro": 3}


def _check_quota(db: Session, user: User | None, settings: Settings, *, visual: bool) -> float:
    """Kaster feil hvis brukeren ikke kan lage en jobb nå. Returnerer lengste tillatte video."""
    if user is None:
        raise HTTPException(status_code=401, detail="Please log in to create clips.")
    limits = plan_limits(settings, user.plan)
    if visual and not limits.visual_mode:
        raise HTTPException(status_code=402, detail="Visual mode is part of Pro.")
    if repo.active_jobs(db, user.id) >= MAX_ACTIVE_JOBS.get(user.plan, 1):
        raise HTTPException(
            status_code=429,
            detail="Wait until your current video is done before starting a new one.",
        )
    allowed = allowed_seconds(settings, limits, repo.used_seconds(db, user.id))
    if allowed < settings.min_video_seconds:
        hint = " Upgrade to Pro for more." if user.plan != "pro" else ""
        raise HTTPException(
            status_code=402,
            detail=f"You've used your {limits.monthly_minutes} minutes for this month.{hint}",
        )
    return allowed


def _load_job(db: Session, job_id: str, user: User | None = None) -> Job:
    if not job_id.isalnum() or len(job_id) != 32:
        raise HTTPException(status_code=404, detail="Job not found.")
    job = repo.get_job(db, job_id, with_clips=True)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    # Jobber som tilhører en konto vises bare for eieren (404, så ID-er ikke kan prøves ut).
    if job.user_id is not None and (user is None or user.id != job.user_id):
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


@router.get("/config")
def public_config(settings: SettingsDep) -> dict[str, object]:
    """Ikke-sensitive grenser som frontend viser til brukeren."""
    return {
        "max_upload_mb": settings.max_upload_mb,
        "max_video_minutes": int(settings.max_video_seconds // 60),
        "clip_count": settings.clip_count,
        "clip_min_seconds": settings.clip_min_seconds,
        "clip_max_seconds": settings.clip_max_seconds,
        "subtitle_styles": ["bold", "clean", "karaoke"],
        "default_subtitle_style": settings.default_subtitle_style,
        "broll_credit": _broll_credit(settings),
        "visual_mode": settings.visual_mode_available,
        "visual_max_minutes": int(settings.visual_max_minutes),
        "accounts": settings.accounts_enabled,
        "billing": settings.billing_enabled,
        "plans": [plan_limits(settings, p).__dict__ for p in ("free", "pro")]
        if settings.accounts_enabled
        else [],
    }


def _broll_credit(settings: Settings) -> dict[str, str] | None:
    name = provider_name(settings)
    if name is None:
        return None
    label, url = CREDITS[name]
    return {"name": label, "url": url}


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str, settings: SettingsDep, db: DbDep, user: UserDep) -> JobOut:
    return serialize_job(_load_job(db, job_id, user), settings)


@router.post("/jobs/{job_id}/clips/{index}/rerender", status_code=202, response_model=JobOut)
def rerender(
    job_id: str,
    index: int,
    body: RerenderIn,
    settings: SettingsDep,
    db: DbDep,
    dispatcher: DispatcherDep,
    user: UserDep,
) -> JobOut:
    job = _load_job(db, job_id, user)
    if job.status != JobStatus.SUCCEEDED:
        raise HTTPException(status_code=409, detail="The job isn't finished yet.")
    clip: Clip | None = next((c for c in job.clips if c.index == index), None)
    if clip is None:
        raise HTTPException(status_code=404, detail="Clip not found.")
    if clip.status == ClipStatus.RENDERING:
        raise HTTPException(status_code=409, detail="The clip is already being rendered.")
    clip.status = ClipStatus.RENDERING
    clip.subtitle_style = body.subtitle_style
    db.commit()
    dispatcher.rerender_clip(job_id, index, body.subtitle_style)
    db.refresh(job)
    return serialize_job(job, settings)


def _clip_words(settings: Settings, job_id: str, clip: Clip) -> list[Word]:
    path = get_storage(settings).job_dir(job_id) / "transcript.json"
    if not path.is_file():
        raise HTTPException(
            status_code=410, detail="The source files have been deleted after the retention period."
        )
    words = Transcript.load(path).words
    return [w for w in words if w.end > clip.start and w.start < clip.end and w.text.strip()]


def _finished_clip(db: Session, job_id: str, index: int, user: User | None) -> tuple[Job, Clip]:
    job = _load_job(db, job_id, user)
    if job.status != JobStatus.SUCCEEDED:
        raise HTTPException(status_code=409, detail="The job isn't finished yet.")
    clip: Clip | None = next((c for c in job.clips if c.index == index), None)
    if clip is None:
        raise HTTPException(status_code=404, detail="Clip not found.")
    return job, clip


@router.get("/jobs/{job_id}/clips/{index}/transcript", response_model=ClipTranscriptOut)
def clip_transcript(
    job_id: str, index: int, settings: SettingsDep, db: DbDep, user: UserDep
) -> ClipTranscriptOut:
    """Ordene i klippet, og hvilke som er slettet (for tekstredigering)."""
    _, clip = _finished_clip(db, job_id, index, user)
    words = _clip_words(settings, job_id, clip)
    cuts = clip.cut_list
    removed = [
        i for i, w in enumerate(words) if any(a <= (w.start + w.end) / 2 <= b for a, b in cuts)
    ]
    return ClipTranscriptOut(
        words=[WordOut(text=w.text.strip(), start=w.start, end=w.end) for w in words],
        removed=removed,
    )


@router.post("/jobs/{job_id}/clips/{index}/edit", status_code=202, response_model=JobOut)
def edit_clip(
    job_id: str,
    index: int,
    body: EditIn,
    settings: SettingsDep,
    db: DbDep,
    dispatcher: DispatcherDep,
    user: UserDep,
) -> JobOut:
    """Tekstbasert redigering: slettede ord kuttes ut av videoen, og klippet rendres på nytt."""
    job, clip = _finished_clip(db, job_id, index, user)
    if clip.status == ClipStatus.RENDERING:
        raise HTTPException(status_code=409, detail="The clip is already being rendered.")
    words = _clip_words(settings, job_id, clip)
    if any(not 0 <= i < len(words) for i in body.removed):
        raise InputValidationError("ugyldig ordindeks", user_message="Unknown word in the edit.")
    if words and len(set(body.removed)) >= len(words):
        raise InputValidationError("alt slettet", user_message="You can't remove every word.")
    cuts = cuts_for_removed_words(words, body.removed, clip_start=clip.start, clip_end=clip.end)
    try:
        remaining = Timeline.with_cuts(clip.start, clip.end, cuts).duration
    except ValueError:
        remaining = 0.0
    if remaining < 3:
        raise InputValidationError(
            "for kort etter kutt", user_message="The clip would be shorter than 3 seconds."
        )
    style = body.subtitle_style or clip.subtitle_style
    clip.cuts = json.dumps(cuts) if cuts else None
    clip.status = ClipStatus.RENDERING
    clip.subtitle_style = style
    db.commit()
    dispatcher.rerender_clip(job_id, index, style)
    db.refresh(job)
    return serialize_job(job, settings)


@router.get("/files")
def serve_file(
    k: str, e: str, s: str, settings: SettingsDep, dl: str | None = None
) -> FileResponse:
    if not verify_signature(settings.secret_key.get_secret_value(), k, e, s):
        raise HTTPException(status_code=403, detail="The link is invalid or has expired.")
    path: Path = get_storage(settings).path(k)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="The file no longer exists.")
    media = MEDIA_TYPES.get(path.suffix, "application/octet-stream")
    filename = sanitize_filename(dl) if dl else None
    return FileResponse(
        path,
        media_type=media,
        filename=filename,
        content_disposition_type="attachment" if filename else "inline",
        headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"},
    )
