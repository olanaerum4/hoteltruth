"""Pipelinen for én jobb. Hvert steg er idempotent: ferdige mellomresultater gjenbrukes.

Laget er uavhengig av DB og kø; fremdrift rapporteres via `Reporter`.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from core.audio import extract_audio
from core.broll import fetch_broll, get_provider
from core.config import Settings
from core.errors import InputValidationError, KlippError
from core.ingest import download_url, find_source
from core.llm.budget import LLMBudget
from core.llm.client import LLMClient
from core.llm.enrich import ClipExtras, dump_extras, enrich_clips, load_extras
from core.llm.select import select_moments
from core.llm.validate import Moment
from core.logging import step_context
from core.probe import MediaInfo, probe, validate_media
from core.render.cards import render_cards
from core.render.render import ClipSpec, RenderResult, render_clips
from core.storage import LocalStorage, atomic_write_text
from core.transcribe.base import Transcriber, Transcript
from core.visual import select_moments_visual

log = logging.getLogger("klipp.pipeline")

# Fremdrift (0–1) ved starten av hvert steg.
PROGRESS = {
    "download": 0.02,
    "probe": 0.15,
    "extract_audio": 0.18,
    "transcribe": 0.22,
    "select": 0.55,
    "enrich": 0.62,
    "render": 0.68,
    "done": 1.0,
}


class Reporter(Protocol):
    def step(self, step: str, progress: float) -> None: ...
    def source_info(self, *, title: str | None, duration: float) -> None: ...
    def moments(self, moments: list[Moment]) -> list[tuple[int, str]]:
        """Lagrer valgte øyeblikk og returnerer (indeks, stil) per klipp som skal rendres."""
        ...

    def clip_rendered(self, result: RenderResult, storage: LocalStorage) -> None: ...
    def llm_usage(self, budget: LLMBudget) -> None: ...


@dataclass
class JobInput:
    job_id: str
    source_type: str
    source_url: str | None
    subtitle_style: str
    visual_mode: bool = False


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        storage: LocalStorage,
        reporter: Reporter,
        *,
        transcriber_factory: Callable[[], Transcriber],
        llm_factory: Callable[[], LLMClient],
        visual_select: Callable[..., list[Moment]] | None = None,
    ) -> None:
        self.settings = settings
        self.storage = storage
        self.reporter = reporter
        self.transcriber_factory = transcriber_factory
        self.llm_factory = llm_factory
        self.visual_select = visual_select or select_moments_visual

    # -- steg --------------------------------------------------------------------------

    def run(self, job: JobInput) -> list[RenderResult]:
        job_dir = self.storage.job_dir(job.job_id)
        source, title = self._download(job, job_dir)
        info = self._probe(source, job_dir, title)
        audio = self._extract_audio(source, job_dir)
        transcript = self._transcribe(audio, job_dir)
        moments = self._select(transcript, job_dir, source=source, visual=job.visual_mode)
        extras = self._enrich(transcript, moments, job_dir)
        results = self._render(source, job_dir, info, transcript, moments, extras)
        self._cards(job_dir, transcript, moments, extras, [r.index for r in results if not r.error])
        self.reporter.step("done", PROGRESS["done"])
        return results

    def _download(self, job: JobInput, job_dir: Path) -> tuple[Path, str | None]:
        self.reporter.step("download", PROGRESS["download"])
        with step_context("download", log):
            existing = find_source(job_dir)
            meta = _read_json(job_dir / "meta.json")
            if existing is not None:
                log.info("source exists, skipping download")
                title = meta.get("title")
                return existing, title if isinstance(title, str) else None
            if job.source_type != "url" or not job.source_url:
                raise InputValidationError(
                    "kildefil mangler", user_message="The uploaded file no longer exists."
                )
            result = download_url(job.source_url, job_dir, self.settings)
            return result.path, result.title

    def _probe(self, source: Path, job_dir: Path, title: str | None) -> MediaInfo:
        self.reporter.step("probe", PROGRESS["probe"])
        with step_context("probe", log):
            info = probe(source)
            validate_media(
                info,
                min_seconds=self.settings.min_video_seconds,
                max_seconds=self.settings.max_video_seconds,
            )
            meta = {
                "title": title,
                "duration": info.duration,
                "width": info.width,
                "height": info.height,
            }
            atomic_write_text(job_dir / "meta.json", json.dumps(meta))
            self.reporter.source_info(title=title, duration=info.duration)
            return info

    def _extract_audio(self, source: Path, job_dir: Path) -> Path:
        self.reporter.step("extract_audio", PROGRESS["extract_audio"])
        with step_context("extract_audio", log):
            audio = job_dir / "audio.wav"
            if audio.is_file():
                log.info("audio exists, skipping")
                return audio
            return extract_audio(source, audio, threads=self.settings.ffmpeg_threads)

    def _transcribe(self, audio: Path, job_dir: Path) -> Transcript:
        self.reporter.step("transcribe", PROGRESS["transcribe"])
        with step_context("transcribe", log):
            path = job_dir / "transcript.json"
            if path.is_file():
                log.info("transcript exists, skipping")
                return Transcript.load(path)
            transcript = self.transcriber_factory().transcribe(audio)
            atomic_write_text(path, transcript.to_json())
            log.info(
                "transcribed",
                extra={"words": len(transcript.words), "language": transcript.language},
            )
            return transcript

    def _select(
        self,
        transcript: Transcript,
        job_dir: Path,
        *,
        source: Path | None = None,
        visual: bool = False,
    ) -> list[Moment]:
        self.reporter.step("select", PROGRESS["select"])
        with step_context("select", log):
            path = job_dir / "moments.json"
            if path.is_file():
                log.info("moments exist, skipping llm")
                return [Moment(**m) for m in json.loads(path.read_text())]
            s = self.settings
            use_visual = visual and source is not None and s.visual_mode_available
            if use_visual and transcript.duration > s.visual_max_minutes * 60:
                log.warning("video too long for visual mode, using transcript only")
                use_visual = False
            budget = LLMBudget(
                max_calls=s.llm_max_calls_per_job,
                max_tokens=s.visual_max_tokens_per_job if use_visual else s.llm_max_tokens_per_job,
            )
            try:
                if use_visual:
                    assert source is not None
                    moments = self.visual_select(transcript, source, job_dir, s, budget)
                else:
                    moments = select_moments(
                        transcript,
                        self.llm_factory(),
                        budget,
                        count=s.clip_count,
                        min_seconds=s.clip_min_seconds,
                        max_seconds=s.clip_max_seconds,
                        max_revisions=s.llm_max_revisions,
                        max_output_tokens=s.llm_max_output_tokens,
                        chunk_seconds=s.llm_chunk_seconds,
                        overlap_seconds=s.llm_chunk_overlap_seconds,
                        structured_output=s.llm_backend != "fake",
                    )
            finally:
                self.reporter.llm_usage(budget)
            atomic_write_text(path, json.dumps([m.to_dict() for m in moments], ensure_ascii=False))
            return moments

    def _enrich(
        self, transcript: Transcript, moments: list[Moment], job_dir: Path
    ) -> dict[int, ClipExtras]:
        """Fargede nøkkelord, emojier og B-roll. Feil her stopper aldri jobben."""
        s = self.settings
        provider = get_provider(s) if s.broll_max_per_clip else None
        if not s.caption_extras and provider is None and not s.quote_cards:
            return {}
        self.reporter.step("enrich", PROGRESS["enrich"])
        with step_context("enrich", log):
            path = job_dir / "enrich.json"
            if path.is_file():
                extras = load_extras(json.loads(path.read_text(encoding="utf-8")))
            else:
                budget = LLMBudget(max_calls=2, max_tokens=s.llm_max_tokens_per_job)
                try:
                    extras = enrich_clips(
                        moments,
                        transcript.words,
                        self.llm_factory(),
                        budget,
                        max_broll=s.broll_max_per_clip if provider else 0,
                        structured_output=s.llm_backend != "fake",
                    )
                except KlippError as exc:
                    log.warning(
                        "enrichment failed, continuing without", extra={"detail": exc.detail}
                    )
                    extras = {}
                finally:
                    self.reporter.llm_usage(budget)
            if not s.caption_extras:
                for ex in extras.values():
                    ex.highlights.clear()
                    ex.emojis.clear()
            if provider is not None:
                stats = fetch_broll(extras, job_dir, provider, target_height=s.output_height)
                log.info("broll fetched", extra=stats)
            atomic_write_text(path, json.dumps(dump_extras(extras), ensure_ascii=False))
            return extras

    def _render(
        self,
        source: Path,
        job_dir: Path,
        info: MediaInfo,
        transcript: Transcript,
        moments: list[Moment],
        extras: dict[int, ClipExtras] | None = None,
    ) -> list[RenderResult]:
        self.reporter.step("render", PROGRESS["render"])
        with step_context("render", log):
            plan = self.reporter.moments(moments)
            specs = [
                ClipSpec(index=i, start=moments[i - 1].start, end=moments[i - 1].end, style=style)
                for i, style in plan
            ]
            done = 0
            span = PROGRESS["done"] - PROGRESS["render"]

            def on_done(result: RenderResult) -> None:
                nonlocal done
                done += 1
                self.reporter.clip_rendered(result, self.storage)
                self.reporter.step(
                    "render", PROGRESS["render"] + span * done / max(len(specs), 1) * 0.99
                )

            return render_clips(
                source,
                job_dir,
                specs,
                transcript.words,
                src_size=info.display_size,
                settings=self.settings,
                on_done=on_done,
                has_audio=info.has_audio,
                extras=extras,
            )

    def _cards(
        self,
        job_dir: Path,
        transcript: Transcript,
        moments: list[Moment],
        extras: dict[int, ClipExtras] | None,
        indices: list[int],
    ) -> None:
        """Sitatkort og karusell for deling. Best effort: feil her stopper aldri jobben."""
        if not self.settings.quote_cards or not indices:
            return
        with step_context("cards", log):
            title = _read_json(job_dir / "meta.json").get("title")
            try:
                render_cards(
                    job_dir,
                    moments,
                    sorted(indices),
                    transcript.words,
                    extras,
                    title=title if isinstance(title, str) else None,
                )
            except Exception:
                log.exception("quote cards failed, continuing without")


def _read_json(path: Path) -> dict[str, object]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def load_job_extras(job_dir: Path) -> dict[int, ClipExtras]:
    """Berikelsen for en jobb (tom hvis den mangler), brukt ved ny rendering."""
    path = job_dir / "enrich.json"
    if not path.is_file():
        return {}
    try:
        return load_extras(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError):
        return {}
