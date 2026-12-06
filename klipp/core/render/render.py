"""Rendering av klipp: kutt, 9:16-beskjæring, innbrente undertekster og miniatyrbilde."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from core import ffmpeg, metrics
from core.config import Settings
from core.errors import KlippError, RenderError
from core.logging import job_id_var, step_var
from core.render.crop import Crop, center_crop
from core.storage import atomic_path, atomic_write_text
from core.subtitles.ass import generate_ass
from core.subtitles.styles import get_style
from core.transcribe.base import Word

log = logging.getLogger("klipp.render")


@dataclass(frozen=True)
class ClipSpec:
    index: int
    start: float
    end: float
    style: str


@dataclass
class RenderResult:
    index: int
    video: Path | None
    thumbnail: Path | None
    width: int
    height: int
    error: str | None = None


def clip_paths(job_dir: Path, index: int, style: str) -> tuple[Path, Path, Path]:
    name = f"clip_{index:02d}"
    return (
        job_dir / "clips" / f"{name}.mp4",
        job_dir / "thumbs" / f"{name}.jpg",
        job_dir / "subs" / f"{name}_{style}.ass",
    )


def build_render_command(
    source: Path,
    subtitles: Path,
    output: Path,
    *,
    start: float,
    duration: float,
    crop: Crop,
    width: int,
    height: int,
    threads: int = 0,
    preset: str = "veryfast",
) -> list[str]:
    vf = ",".join(
        [
            crop.filter(),
            f"scale={width}:{height}:flags=lanczos",
            "setsar=1",
            ffmpeg.subtitles_filter(subtitles),
            "format=yuv420p",
        ]
    )
    return [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-ss",
        f"{start:.3f}",
        "-i",
        str(source),
        "-t",
        f"{duration:.3f}",
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-crf",
        "20",
        "-profile:v",
        "high",
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-threads",
        str(threads),
        "-movflags",
        "+faststart",
        "-avoid_negative_ts",
        "make_zero",
        str(output),
    ]


def build_thumbnail_command(video: Path, output: Path, *, at: float, width: int) -> list[str]:
    return [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-ss",
        f"{at:.3f}",
        "-i",
        str(video),
        "-frames:v",
        "1",
        "-vf",
        f"scale={width}:-2",
        "-q:v",
        "3",
        str(output),
    ]


def render_clip(
    source: Path,
    job_dir: Path,
    spec: ClipSpec,
    words: list[Word],
    *,
    src_size: tuple[int, int],
    settings: Settings,
) -> RenderResult:
    width, height = settings.output_width, settings.output_height
    video, thumb, subs = clip_paths(job_dir, spec.index, spec.style)
    style = get_style(spec.style)
    ass = generate_ass(
        words,
        clip_start=spec.start,
        clip_end=spec.end,
        style=style,
        width=width,
        height=height,
        font=settings.subtitle_font,
    )
    atomic_write_text(subs, ass)
    crop = center_crop(src_size[0], src_size[1], width, height)
    duration = spec.end - spec.start
    started = time.perf_counter()
    with atomic_path(video) as tmp:
        ffmpeg.run(
            build_render_command(
                source,
                subs,
                tmp,
                start=spec.start,
                duration=duration,
                crop=crop,
                width=width,
                height=height,
                threads=settings.ffmpeg_threads,
                preset=settings.ffmpeg_preset,
            ),
            timeout=max(600.0, duration * 30),
        )
    with atomic_path(thumb) as tmp:
        ffmpeg.run(
            build_thumbnail_command(video, tmp, at=min(1.5, duration / 2), width=min(540, width)),
            timeout=120,
        )
    metrics.CLIPS_RENDERED.inc()
    log.info(
        "clip rendered",
        extra={
            "clip": spec.index,
            "style": spec.style,
            "clip_s": round(duration, 2),
            "render_s": round(time.perf_counter() - started, 2),
        },
    )
    return RenderResult(spec.index, video, thumb, width, height)


def render_clips(
    source: Path,
    job_dir: Path,
    specs: list[ClipSpec],
    words: list[Word],
    *,
    src_size: tuple[int, int],
    settings: Settings,
    on_done: Callable[[RenderResult], None] | None = None,
) -> list[RenderResult]:
    """Rendrer klipp parallelt (maks `RENDER_CONCURRENCY`). Feiler bare hvis alle feiler."""
    job_id, step = job_id_var.get(), step_var.get()

    def task(spec: ClipSpec) -> RenderResult:
        # Kopier loggkonteksten inn i arbeidertråden.
        t1, t2 = job_id_var.set(job_id), step_var.set(step)
        try:
            return render_clip(source, job_dir, spec, words, src_size=src_size, settings=settings)
        except KlippError as exc:
            log.error("clip render failed", extra={"clip": spec.index, "detail": exc.detail})
            return RenderResult(spec.index, None, None, 0, 0, error=exc.user_message)
        finally:
            job_id_var.reset(t1)
            step_var.reset(t2)

    results: list[RenderResult] = []
    with ThreadPoolExecutor(
        max_workers=settings.render_concurrency, thread_name_prefix="render"
    ) as pool:
        futures = [pool.submit(task, s) for s in specs]
        for fut in as_completed(futures):
            res = fut.result()
            results.append(res)
            if on_done:
                on_done(res)
    results.sort(key=lambda r: r.index)
    if specs and all(r.error for r in results):
        raise RenderError(f"alle {len(specs)} klipp feilet: {results[0].error}")
    return results
