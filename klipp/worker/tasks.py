"""Celery-oppgaver: kjør jobb, ny rendering av ett klipp og opprydding."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from celery import Task

from core import metrics
from core.accounts import allowed_seconds, plan_limits, watermarked
from core.config import Settings, get_settings
from core.errors import KlippError, RenderError
from core.ingest import find_source
from core.llm.client import get_llm_client
from core.logging import job_context, step_context
from core.mail import send_mail
from core.pipeline import JobInput, Pipeline, load_job_extras
from core.probe import probe
from core.render.edits import ClipEdits, trim_bounds
from core.render.render import ClipSpec, render_clip
from core.storage import get_storage
from core.transcribe import get_transcriber
from core.transcribe.base import Transcript
from db import repo
from db.models import ClipStatus, Job, JobStatus, User
from db.session import session_scope
from worker.celery_app import celery_app
from worker.reporter import DbReporter

log = logging.getLogger("klipp.worker")
MAX_RETRIES = 3


def _settings() -> Settings:
    return get_settings()


def _fail(settings: Settings, job_id: str, code: str, message: str) -> None:
    with session_scope(settings.database_url) as s:
        repo.update_job(s, job_id, status=JobStatus.FAILED, error_code=code, error_message=message)
    metrics.JOBS_FINISHED.labels(status="failed").inc()


def _watermark_settings(s: Any, settings: Settings, user_id: int | None) -> Settings:
    """Gratisbrukere får et lite «snipt»-merke på klippene. Betalende slipper."""
    if settings.watermark or not settings.accounts_enabled:
        return settings
    user = s.get(User, user_id) if user_id else None
    if not watermarked(settings, user.plan if user else None):
        return settings
    return settings.model_copy(update={"watermark": True})


def _settings_for_user(s: Any, settings: Settings, job: Job) -> Settings:
    """Med kontoer: begrens videolengden til det brukeren har igjen av kvoten, og
    legg på vannmerke for gratisbrukere."""
    if not settings.accounts_enabled or job.user_id is None:
        return settings
    user = s.get(User, job.user_id)
    if user is None:
        return settings
    settings = _watermark_settings(s, settings, user.id)
    limits = plan_limits(settings, user.plan)
    allowed = allowed_seconds(
        settings,
        limits,
        repo.used_seconds(s, user.id, exclude_job=job.id),
        repo.topup_minutes(s, user.id),
    )
    # Aldri under minimumslengden, ellers blir feilmeldingen misvisende.
    allowed = max(allowed, settings.min_video_seconds)
    if allowed >= settings.max_video_seconds:
        return settings
    return settings.model_copy(update={"max_video_seconds": allowed})


def run_job(
    job_id: str, settings: Settings, *, attempt: int = 0, max_retries: int = MAX_RETRIES
) -> str:
    """Kjører hele pipelinen. Returnerer 'retry' hvis feilen er forbigående og det er forsøk igjen."""
    with job_context(job_id):
        with session_scope(settings.database_url) as s:
            job = repo.get_job(s, job_id)
            if job is None:
                log.warning("job not found")
                return "missing"
            if job.status in JobStatus.TERMINAL:
                log.info("job already finished", extra={"status": job.status})
                return job.status
            job.status = JobStatus.RUNNING
            job_input = JobInput(
                job.id,
                job.source_type,
                job.source_url,
                job.subtitle_style,
                visual_mode=bool(job.visual_mode),
            )
            job_settings = _settings_for_user(s, settings, job)

        pipeline = Pipeline(
            job_settings,
            get_storage(settings),
            DbReporter(settings.database_url, job_id, job_input.subtitle_style),
            transcriber_factory=lambda: get_transcriber(settings),
            llm_factory=lambda: get_llm_client(settings),
        )
        try:
            results = pipeline.run(job_input)
        except KlippError as exc:
            if exc.retryable and attempt < max_retries:
                log.warning(
                    "transient error, will retry",
                    extra={"code": exc.code, "detail": exc.detail, "attempt": attempt + 1},
                )
                return "retry"
            log.error("job failed", extra={"code": exc.code, "detail": exc.detail})
            _fail(settings, job_id, exc.code, exc.user_message)
            return JobStatus.FAILED
        except Exception:
            log.exception("job crashed")
            _fail(
                settings,
                job_id,
                "internal_error",
                "Something went wrong while processing. Please try again later.",
            )
            return JobStatus.FAILED

        failed = [r for r in results if r.error]
        with session_scope(settings.database_url) as s:
            repo.update_job(
                s,
                job_id,
                status=JobStatus.SUCCEEDED,
                step="done",
                progress=1.0,
                error_code="partial_render" if failed else None,
                error_message=f"{len(failed)} of {len(results)} clips could not be rendered."
                if failed
                else None,
            )
        metrics.JOBS_FINISHED.labels(status="succeeded").inc()
        log.info("job succeeded", extra={"clips": len(results), "failed_clips": len(failed)})
        notify_job_done(settings, job_id, len(results) - len(failed))
        return JobStatus.SUCCEEDED


def notify_job_done(settings: Settings, job_id: str, clip_count: int) -> bool:
    """E-post til eieren om at klippene er klare. Feil her stopper aldri jobben."""
    if not settings.accounts_enabled or not settings.notify_job_done or clip_count <= 0:
        return False
    try:
        with session_scope(settings.database_url) as s:
            job = repo.get_job(s, job_id)
            user = s.get(User, job.user_id) if job and job.user_id else None
            if job is None or user is None:
                return False
            email, title = user.email, (job.title or "").strip()
        base = settings.public_base_url.rstrip("/")
        hours = int(settings.retention_hours)
        what = f"«{title[:80]}»" if title else "your video"
        noun = "clip is" if clip_count == 1 else "clips are"
        body = (
            f"Good news! {clip_count} {noun} ready from {what}.\n\n"
            f"Watch, edit and download them here:\n{base}/job.html?id={job_id}\n\n"
            f"Clips are deleted automatically after {hours} hours, so download the ones "
            "you want to keep.\n\n"
            "Happy posting!\nSnipt\n\n"
            f"Questions? Reply to this email or visit {base}/support.html"
        )
        subject = f"Your {clip_count} {'clip is' if clip_count == 1 else 'clips are'} ready 🎬"
        return send_mail(settings, email, subject, body)
    except Exception:
        log.exception("could not send job-done email")
        return False


@celery_app.task(bind=True, name="klipp.process_job", max_retries=MAX_RETRIES)
def process_job(self: Task, job_id: str) -> str:
    settings = _settings()
    outcome = run_job(
        job_id, settings, attempt=self.request.retries, max_retries=self.max_retries or 0
    )
    if outcome == "retry":
        raise self.retry(countdown=min(300, 15 * 2**self.request.retries))
    return outcome


def enqueue_job(job_id: str, settings: Settings | None = None) -> None:
    """Legger jobben i køen. Betalte planer får høyere prioritet (Studio først)."""
    settings = settings or get_settings()
    priority = plan_limits(settings, "free").priority
    if settings.accounts_enabled:
        with session_scope(settings.database_url) as s:
            job = repo.get_job(s, job_id)
            user = s.get(User, job.user_id) if job and job.user_id else None
            if user is not None:
                priority = plan_limits(settings, user.plan).priority
    process_job.apply_async((job_id,), priority=priority)


def rerender(job_id: str, index: int, style: str, settings: Settings) -> bool:
    storage = get_storage(settings)
    with job_context(job_id), step_context("rerender", log):
        try:
            job_dir = storage.job_dir(job_id)
            source = find_source(job_dir)
            transcript_path = job_dir / "transcript.json"
            if source is None or not transcript_path.is_file():
                raise RenderError(
                    "kildefiler mangler",
                    user_message="The source files have been deleted, so the clip can't be re-rendered.",
                )
            with session_scope(settings.database_url) as s:
                clip = repo.get_clip(s, job_id, index)
                if clip is None:
                    return False
                edits = ClipEdits.from_json(clip.edits)
                start, end = trim_bounds(edits, clip.start, clip.end)
                job = repo.get_job(s, job_id)
                # Planen sjekkes på nytt: oppgraderer man, forsvinner merket ved neste lagring.
                settings = _watermark_settings(s, settings, job.user_id if job else None)
                spec = ClipSpec(
                    index=index,
                    start=start,
                    end=end,
                    style=style,
                    cuts=tuple(clip.cut_list),
                )
            info = probe(source)
            words = Transcript.load(transcript_path).words
            result = render_clip(
                source,
                job_dir,
                spec,
                words,
                src_size=info.display_size,
                settings=settings,
                has_audio=info.has_audio,
                extras=load_job_extras(job_dir).get(index),
                edits=edits,
            )
        except KlippError as exc:
            log.error("rerender failed", extra={"detail": exc.detail})
            with session_scope(settings.database_url) as s:
                repo.update_clip(
                    s, job_id, index, status=ClipStatus.FAILED, error_message=exc.user_message
                )
            return False
        assert result.video is not None and result.thumbnail is not None
        with session_scope(settings.database_url) as s:
            repo.update_clip(
                s,
                job_id,
                index,
                status=ClipStatus.READY,
                subtitle_style=style,
                video_key=storage.key_for(result.video),
                thumb_key=storage.key_for(result.thumbnail),
                width=result.width,
                height=result.height,
                error_message=None,
            )
        return True


@celery_app.task(name="klipp.rerender_clip")
def rerender_clip(job_id: str, index: int, style: str) -> bool:
    return rerender(job_id, index, style, _settings())


def cleanup(settings: Settings, *, now: datetime | None = None) -> dict[str, Any]:
    """Sletter filer for jobber eldre enn RETENTION_HOURS og markerer dem som utløpt."""
    now = now or datetime.now(UTC)
    cutoff = now - timedelta(hours=settings.retention_hours)
    storage = get_storage(settings)
    expired: list[str] = []
    with session_scope(settings.database_url) as s:
        for job in repo.jobs_created_before(s, cutoff):
            if (
                job.status == JobStatus.RUNNING
                and job.updated_at
                and _aware(job.updated_at) > cutoff
            ):
                continue
            storage.delete_job(job.id)
            job.status = JobStatus.EXPIRED
            job.error_code = "expired"
            job.error_message = "This job was deleted after the retention period."
            for clip in job.clips:
                clip.video_key = None
                clip.thumb_key = None
            expired.append(job.id)
        known = {j for (j,) in s.query(Job.id).all()}
        sessions = repo.delete_expired_sessions(s)
    orphans = 0
    jobs_root = storage.root / "jobs"
    if jobs_root.is_dir():
        for d in jobs_root.iterdir():
            if (
                d.is_dir()
                and d.name not in known
                and datetime.fromtimestamp(d.stat().st_mtime, UTC) < cutoff
            ):
                storage.delete_job(d.name)
                orphans += 1
    summary = {"expired": len(expired), "orphans": orphans, "sessions": sessions}
    log.info("cleanup finished", extra=summary)
    return summary


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


@celery_app.task(name="klipp.cleanup_expired")
def cleanup_expired() -> str:
    return json.dumps(cleanup(_settings()))
