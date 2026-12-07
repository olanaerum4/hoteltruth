"""Rendering av klipp: kutt, 9:16-beskjæring, innbrente undertekster og miniatyrbilde."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from core import ffmpeg, metrics
from core.config import Settings
from core.errors import KlippError, RenderError
from core.llm.enrich import ClipExtras
from core.logging import job_id_var, step_var
from core.render.crop import Crop, center_crop
from core.render.edits import (
    ClipEdits,
    apply_extras,
    apply_word_text,
    manual_crop,
    style_with_edits,
)
from core.render.face import find_speaker, get_detector, plan_keyframes, sample_frames
from core.render.timeline import Timeline
from core.storage import atomic_path, atomic_write_text
from core.subtitles.ass import generate_ass
from core.subtitles.emoji import render_emoji
from core.subtitles.styles import SubtitleStyle, get_style
from core.transcribe.base import Word

log = logging.getLogger("klipp.render")

FACE_CACHE_VERSION = 3  # øk når sporingen endres, så gamle utsnitt beregnes på nytt


@dataclass(frozen=True)
class ClipSpec:
    index: int
    start: float
    end: float
    style: str
    # Deler av klippet (kildetid) som brukeren har slettet i tekstredigering
    cuts: tuple[tuple[float, float], ...] = ()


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


@dataclass(frozen=True)
class Overlay:
    """Noe som legges oppå videoen i et tidsrom (utdatatid).

    `kind="video"` er B-roll som dekker hele bildet. `kind="image"` er et bilde
    (for eksempel en emoji) med posisjon og bredde i piksler.
    """

    path: Path
    start: float
    end: float
    kind: str = "video"
    x: int = 0
    y: int = 0
    width: int = 0


def _between(start: float, end: float) -> str:
    return f"enable='between(t,{start:.3f},{end:.3f})'"


def build_render_command(
    source: Path,
    subtitles: Path,
    output: Path,
    *,
    timeline: Timeline,
    crop: Crop,
    width: int,
    height: int,
    has_audio: bool = True,
    overlays: Sequence[Overlay] = (),
    threads: int = 0,
    preset: str = "veryfast",
) -> list[str]:
    """Bygger én ffmpeg-kommando: kutt (ett eller flere segmenter), beskjæring,
    B-roll, undertekster og bilder (emojier), i den rekkefølgen."""
    inputs = [
        "-ss",
        f"{timeline.start:.3f}",
        "-t",
        f"{timeline.end - timeline.start:.3f}",
        "-i",
        str(source),
    ]
    graph: list[str] = []
    frame = f"{crop.filter()},scale={width}:{height}:flags=lanczos,setsar=1"
    if timeline.is_simple:
        graph.append(f"[0:v]{frame}[base]")
        audio_map = "0:a:0?"
    else:
        parts = []
        for k, (a, b) in enumerate(timeline.segments):
            ra, rb = a - timeline.start, b - timeline.start
            graph.append(f"[0:v]trim=start={ra:.3f}:end={rb:.3f},setpts=PTS-STARTPTS[v{k}]")
            parts.append(f"[v{k}]")
            if has_audio:
                graph.append(f"[0:a]atrim=start={ra:.3f}:end={rb:.3f},asetpts=PTS-STARTPTS[a{k}]")
                parts.append(f"[a{k}]")
        n = len(timeline.segments)
        outs = "[vc][ac]" if has_audio else "[vc]"
        graph.append(f"{''.join(parts)}concat=n={n}:v=1:a={1 if has_audio else 0}{outs}")
        graph.append(f"[vc]{frame}[base]")
        audio_map = "[ac]"
    cur = "base"
    idx = 1
    videos = [o for o in overlays if o.kind == "video"]
    images = [o for o in overlays if o.kind == "image"]
    for n, o in enumerate(videos):
        inputs += ["-t", f"{o.end - o.start:.3f}", "-i", str(o.path)]
        graph.append(
            f"[{idx}:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,setpts=PTS-STARTPTS+{o.start:.3f}/TB[b{n}]"
        )
        graph.append(f"[{cur}][b{n}]overlay=eof_action=pass:{_between(o.start, o.end)}[ob{n}]")
        cur, idx = f"ob{n}", idx + 1
    graph.append(f"[{cur}]{ffmpeg.subtitles_filter(subtitles)}[subs]")
    cur = "subs"
    for n, o in enumerate(images):
        inputs += ["-i", str(o.path)]
        graph.append(f"[{idx}:v]scale={o.width}:-1[e{n}]")
        graph.append(f"[{cur}][e{n}]overlay=x={o.x}:y={o.y}:{_between(o.start, o.end)}[oe{n}]")
        cur, idx = f"oe{n}", idx + 1
    graph.append(f"[{cur}]format=yuv420p[vout]")
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error", *inputs]
    cmd += ["-filter_complex", ";".join(graph), "-map", "[vout]", "-map", audio_map]
    cmd += [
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
        "-t",
        f"{timeline.duration:.3f}",
        "-threads",
        str(threads),
        "-movflags",
        "+faststart",
        str(output),
    ]
    return cmd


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


def extra_overlays(
    extras: ClipExtras | None,
    timeline: Timeline,
    job_dir: Path,
    *,
    style: SubtitleStyle,
    settings: Settings,
) -> list[Overlay]:
    """B-roll og emojier fra berikelsen, plassert i utdatatid."""
    if extras is None:
        return []
    width, height = settings.output_width, settings.output_height
    out: list[Overlay] = []
    for b in extras.broll:
        path = job_dir / b.file if b.file else None
        if path is None or not path.is_file():
            continue
        start, end = timeline.to_output_clamped(b.start), timeline.to_output_clamped(b.end)
        if end - start >= 1.0:
            out.append(Overlay(path, start, end, "video"))
    if extras.emojis and settings.emoji_font_path.is_file():
        size = round(height * 0.085)
        line_h = round(style.font_size * height * 1.2)
        pad = round(height * 0.01)
        if style.alignment == 8:  # undertekst oppe: emojien under teksten
            y = style.px(style.margin_v, height) + 2 * line_h + pad
        elif style.alignment == 5:  # midten: over teksten
            y = height // 2 - line_h - size - pad
        else:
            y = height - style.px(style.margin_v, height) - 2 * line_h - size - pad
        for t, emoji in extras.emojis:
            ot = timeline.to_output(t)
            if ot is None:
                continue
            png = render_emoji(emoji, job_dir / "emoji", settings.emoji_font_path)
            if png is None:
                continue
            end = min(ot + 1.6, timeline.duration)
            out.append(
                Overlay(png, ot, end, "image", x=(width - size) // 2, y=max(0, y), width=size)
            )
    return out


def plan_crop(
    source: Path,
    job_dir: Path,
    spec: ClipSpec,
    timeline: Timeline,
    *,
    src_size: tuple[int, int],
    settings: Settings,
    crop_x: float | None = None,
) -> Crop:
    """Senterbeskjæring, eller ansiktssentrert når `CROP_MODE=face` og kilden er bredere.

    `crop_x` (andel av kildebredden) gir et fast, manuelt valgt utsnitt.
    """
    crop = center_crop(src_size[0], src_size[1], settings.output_width, settings.output_height)
    if crop_x is not None and crop.width < src_size[0]:
        return manual_crop(crop, src_size[0], crop_x)
    if settings.crop_mode != "face" or crop.width >= src_size[0]:
        return crop
    cache = job_dir / "face" / f"clip_{spec.index:02d}.json"
    keyframes: list[tuple[float, int]] | None = None
    if cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        if (
            data.get("v") == FACE_CACHE_VERSION
            and data.get("range") == [spec.start, spec.end]
            and data.get("crop_w") == crop.width
        ):
            keyframes = [(float(t), int(x)) for t, x in data["keyframes"]]
    if keyframes is None:
        detector = get_detector(settings.face_model_path)
        if detector is None:
            return crop
        try:
            frames = sample_frames(source, spec.start, spec.end, src_size=src_size)
            positions = find_speaker(frames, detector)
            keyframes = plan_keyframes(positions, src_w=src_size[0], crop_w=crop.width)
        except KlippError as exc:
            log.warning("face tracking failed", extra={"clip": spec.index, "detail": exc.detail})
            return crop
        atomic_write_text(
            cache,
            json.dumps(
                {
                    "v": FACE_CACHE_VERSION,
                    "range": [spec.start, spec.end],
                    "crop_w": crop.width,
                    "keyframes": keyframes,
                }
            ),
        )
        hits = sum(1 for _, x in positions if x is not None)
        log.info(
            "face keyframes",
            extra={
                "clip": spec.index,
                "keyframes": len(keyframes),
                "frames": len(positions),
                "hits": hits,
                "src": f"{src_size[0]}x{src_size[1]}",
            },
        )
    if not keyframes:
        return crop
    out: list[tuple[float, int]] = []
    for t, x in keyframes:
        ot = 0.0 if not out else timeline.to_output_clamped(t)
        if out and ot <= out[-1][0]:
            out[-1] = (out[-1][0], x)
        elif not out or out[-1][1] != x:
            out.append((ot, x))
    return crop.with_keyframes(out)


def render_clip(
    source: Path,
    job_dir: Path,
    spec: ClipSpec,
    words: list[Word],
    *,
    src_size: tuple[int, int],
    settings: Settings,
    has_audio: bool = True,
    overlays: Sequence[Overlay] = (),
    extras: ClipExtras | None = None,
    edits: ClipEdits | None = None,
) -> RenderResult:
    """Rendrer ett klipp. `edits` er brukerens endringer fra redigeringsvisningen."""
    width, height = settings.output_width, settings.output_height
    video, thumb, subs = clip_paths(job_dir, spec.index, spec.style)
    style = style_with_edits(get_style(spec.style), edits)
    extras = apply_extras(extras, edits)
    words = apply_word_text(words, edits)
    try:
        timeline = Timeline.with_cuts(spec.start, spec.end, spec.cuts)
    except ValueError as exc:
        raise RenderError(str(exc), user_message="You removed everything in this clip.") from exc
    source_words = [w for w in words if w.end > spec.start and w.start < spec.end]
    mapped = timeline.map_words_indexed(source_words)
    clip_words = [w for _, w in mapped]
    # Farger slås opp på ordets starttid, avrundet så lagrede tider (fra JSON) treffer.
    hl = {round(t, 3): c for t, c in extras.highlights.items()} if extras else {}
    colors = [hl.get(round(source_words[i].start, 3)) for i, _ in mapped] if extras else None
    overlays = [
        *overlays,
        *extra_overlays(extras, timeline, job_dir, style=style, settings=settings),
    ]
    ass = generate_ass(
        clip_words,
        clip_start=0.0,
        clip_end=timeline.duration,
        colors=colors,
        style=style,
        width=width,
        height=height,
        font=settings.subtitle_font,
        hook_title=edits.hook_title if edits else "",
        watermark=settings.watermark,
    )
    atomic_write_text(subs, ass)
    crop = plan_crop(
        source,
        job_dir,
        spec,
        timeline,
        src_size=src_size,
        settings=settings,
        crop_x=edits.crop_x if edits else None,
    )
    duration = timeline.duration
    started = time.perf_counter()
    with atomic_path(video) as tmp:
        ffmpeg.run(
            build_render_command(
                source,
                subs,
                tmp,
                timeline=timeline,
                crop=crop,
                width=width,
                height=height,
                has_audio=has_audio,
                overlays=overlays,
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
    has_audio: bool = True,
    extras: dict[int, ClipExtras] | None = None,
) -> list[RenderResult]:
    """Rendrer klipp parallelt (maks `RENDER_CONCURRENCY`). Feiler bare hvis alle feiler."""
    job_id, step = job_id_var.get(), step_var.get()

    def task(spec: ClipSpec) -> RenderResult:
        # Kopier loggkonteksten inn i arbeidertråden.
        t1, t2 = job_id_var.set(job_id), step_var.set(step)
        try:
            return render_clip(
                source,
                job_dir,
                spec,
                words,
                src_size=src_size,
                settings=settings,
                has_audio=has_audio,
                extras=(extras or {}).get(spec.index),
            )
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
