"""Redigeringsvisningen: hent alt visningen trenger, og lagre brukerens oppskrift."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from api.deps import DbDep, DispatcherDep, SettingsDep, UserDep
from api.routes import _finished_clip, _signed_url, serialize_job
from api.schemas import JobOut
from core.accounts import watermarked
from core.errors import InputValidationError, KlippError
from core.ingest import find_source
from core.llm.enrich import PALETTE, _is_emoji
from core.pipeline import load_job_extras
from core.probe import probe
from core.render.crop import center_crop
from core.render.edits import MAX_HOOK_CHARS, SIZE_RANGE, ClipEdits, word_key
from core.render.preview import ensure_preview, preview_window
from core.render.timeline import Timeline, cuts_for_removed_words
from core.storage import get_storage
from core.subtitles.styles import STYLES
from core.transcribe.base import Transcript, Word
from db.models import ClipStatus

log = logging.getLogger("klipp.editor")
router = APIRouter(prefix="/api")

MIN_CLIP_SECONDS = 3.0
MAX_CLIP_SECONDS = 180.0
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


class EmojiIn(BaseModel):
    index: int = Field(ge=0)
    emoji: str = Field(max_length=16)


class EditorIn(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    removed: list[int] = Field(default_factory=list, max_length=5000)
    word_text: dict[int, str] = Field(default_factory=dict)
    subtitle_style: Literal["bold", "clean", "karaoke"]
    position: Literal["top", "middle", "bottom"] = "bottom"
    size: float = Field(default=1.0, ge=SIZE_RANGE[0], le=SIZE_RANGE[1])
    # Ordindeks → farge (#RRGGBB), eller tom streng for ingen farge. None = AI-ens valg.
    colors: dict[int, str] | None = None
    emojis: list[EmojiIn] | None = Field(default=None, max_length=50)
    broll: bool = True
    crop_x: float | None = Field(default=None, ge=0, le=1)
    hook_title: str = Field(default="", max_length=MAX_HOOK_CHARS)


def _style_params() -> dict[str, dict[str, Any]]:
    return {
        name: {
            "font_size": s.font_size,
            "primary": s.primary,
            "outline_color": s.outline_color,
            "outline": s.outline,
            "back_color": s.back_color,
            "back_alpha": s.back_alpha,
            "border_style": s.border_style,
            "bold": s.bold,
            "uppercase": s.uppercase,
            "margin_v": s.margin_v,
            "max_chars_per_line": s.max_chars_per_line,
            "max_lines": s.max_lines,
            "highlight": s.highlight,
            "highlight_color": s.highlight_color,
        }
        for name, s in STYLES.items()
    }


def _window_words(words: list[Word], window: tuple[float, float]) -> list[Word]:
    return [w for w in words if w.end > window[0] and w.start < window[1] and w.text.strip()]


def _load(settings: Any, job_id: str) -> tuple[Any, Any, list[Word]]:
    job_dir = get_storage(settings).job_dir(job_id)
    source = find_source(job_dir)
    transcript = job_dir / "transcript.json"
    if source is None or not transcript.is_file():
        raise HTTPException(
            status_code=410, detail="The source files have been deleted after the retention period."
        )
    return job_dir, source, Transcript.load(transcript).words


def _auto_crop_x(job_dir: Any, index: int, src_w: int, crop_w: int) -> float:
    """Midten av utsnittet ansiktssporingen valgte (første nøkkelbilde), ellers midten."""
    cache = job_dir / "face" / f"clip_{index:02d}.json"
    try:
        data = json.loads(cache.read_text(encoding="utf-8"))
        x = int(data["keyframes"][0][1])
        return round((x + crop_w / 2) / src_w, 4)
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return 0.5


@router.get("/jobs/{job_id}/clips/{index}/editor")
def editor_data(
    job_id: str, index: int, settings: SettingsDep, db: DbDep, user: UserDep
) -> dict[str, Any]:
    """Alt redigeringsvisningen trenger. Lager forhåndsvisningen første gang (noen sekunder)."""
    _, clip = _finished_clip(db, job_id, index, user)
    job_dir, source, all_words = _load(settings, job_id)
    try:
        info = probe(source)
    except KlippError as exc:
        raise HTTPException(status_code=410, detail="The source video can't be read.") from exc
    window = preview_window(clip.start, clip.end, info.duration)
    try:
        preview = ensure_preview(source, job_dir, index, window)
    except KlippError as exc:
        log.error("preview failed", extra={"clip": index, "detail": exc.detail})
        raise HTTPException(status_code=500, detail="Couldn't prepare the preview.") from exc
    storage = get_storage(settings)
    edits = ClipEdits.from_json(clip.edits) or ClipEdits()
    start, end = clip.bounds
    words = _window_words(all_words, window)
    cuts = clip.cut_list
    removed = [
        i for i, w in enumerate(words) if any(a <= (w.start + w.end) / 2 <= b for a, b in cuts)
    ]
    src_w, src_h = info.display_size
    crop = center_crop(src_w, src_h, settings.output_width, settings.output_height)
    extras = load_job_extras(job_dir).get(index)
    marked = watermarked(settings, user.plan if user else None)
    return {
        "index": clip.index,
        "title": clip.title,
        "status": clip.status,
        "start": start,
        "end": end,
        "ai_start": clip.start,
        "ai_end": clip.end,
        "window": [preview.start, preview.end],
        "preview_url": _signed_url(settings, storage.key_for(preview.path)),
        "video_url": _signed_url(settings, clip.video_key) if clip.video_key else None,
        "source": {"width": src_w, "height": src_h},
        "crop": {
            "width_fraction": crop.width / src_w,
            "can_reframe": crop.width < src_w,
            "auto_x": _auto_crop_x(job_dir, index, src_w, crop.width),
        },
        "output": {"width": settings.output_width, "height": settings.output_height},
        "watermark": marked,
        "can_upgrade": marked and user is not None and settings.billing_enabled,
        "subtitle_style": clip.subtitle_style,
        "styles": _style_params(),
        "palette": PALETTE,
        "words": [
            {
                "text": edits.word_text.get(word_key(w.start), w.text.strip()),
                "original": w.text.strip(),
                "start": w.start,
                "end": w.end,
            }
            for w in words
        ],
        "removed": removed,
        "edits": {
            "position": edits.position,
            "size": edits.size,
            "colors": edits.colors,
            "emojis": [[t, e] for t, e in edits.emojis] if edits.emojis is not None else None,
            "broll": edits.broll,
            "crop_x": edits.crop_x,
            "hook_title": edits.hook_title,
        },
        "ai": {
            "highlights": [
                {"t": t, "color": c}
                for t, c in sorted((extras.highlights if extras else {}).items())
            ],
            "emojis": [{"t": t, "emoji": e} for t, e in (extras.emojis if extras else [])],
            "broll": [
                {"start": b.start, "end": b.end} for b in (extras.broll if extras else []) if b.file
            ],
        },
    }


@router.post("/jobs/{job_id}/clips/{index}/editor", status_code=202, response_model=JobOut)
def save_editor(
    job_id: str,
    index: int,
    body: EditorIn,
    settings: SettingsDep,
    db: DbDep,
    dispatcher: DispatcherDep,
    user: UserDep,
) -> JobOut:
    """Lagrer oppskriften og rendrer klippet på nytt i full kvalitet."""
    job, clip = _finished_clip(db, job_id, index, user)
    if clip.status == ClipStatus.RENDERING:
        raise HTTPException(status_code=409, detail="The clip is already being rendered.")
    _, source, all_words = _load(settings, job_id)
    info = probe(source)
    window = preview_window(clip.start, clip.end, info.duration)
    tol = 0.05
    if body.start < window[0] - tol or body.end > window[1] + tol or body.end <= body.start:
        raise InputValidationError(
            "trimming utenfor vinduet", user_message="Start and end must be inside the preview."
        )
    start, end = max(body.start, window[0]), min(body.end, window[1])
    if end - start > MAX_CLIP_SECONDS:
        raise InputValidationError(
            "for langt klipp", user_message=f"Clips can be at most {int(MAX_CLIP_SECONDS)} seconds."
        )
    words = _window_words(all_words, window)
    n = len(words)

    def check_index(i: int) -> Word:
        if not 0 <= i < n:
            raise InputValidationError(
                "ugyldig ordindeks", user_message="Unknown word in the edit."
            )
        return words[i]

    # Kutt: bare ord som er innenfor det trimmede klippet teller.
    inside = [i for i, w in enumerate(words) if w.end > start and w.start < end]
    for i in body.removed:
        check_index(i)
    removed_set = set(body.removed)
    inside_words = [words[i] for i in inside]
    removed_inside = [k for k, i in enumerate(inside) if i in removed_set]
    if inside_words and len(removed_inside) >= len(inside_words):
        raise InputValidationError("alt slettet", user_message="You can't remove every word.")
    cuts = cuts_for_removed_words(inside_words, removed_inside, clip_start=start, clip_end=end)
    try:
        remaining = Timeline.with_cuts(start, end, cuts).duration
    except ValueError:
        remaining = 0.0
    if remaining < MIN_CLIP_SECONDS:
        raise InputValidationError(
            "for kort klipp", user_message="The clip would be shorter than 3 seconds."
        )

    word_text: dict[str, str] = {}
    for i, text in body.word_text.items():
        w = check_index(i)
        clean = " ".join(text.split())[:60]
        if not clean:
            raise InputValidationError("tomt ord", user_message="A word can't be empty.")
        if clean != w.text.strip():
            word_text[word_key(w.start)] = clean

    colors: dict[str, str] | None = None
    if body.colors is not None:
        colors = {}
        for i, color in body.colors.items():
            w = check_index(i)
            if color and not _HEX.match(color):
                raise InputValidationError("ugyldig farge", user_message="Unknown color.")
            colors[word_key(w.start)] = color.upper()

    emojis: list[tuple[float, str]] | None = None
    if body.emojis is not None:
        emojis = []
        for e in body.emojis:
            w = check_index(e.index)
            if not _is_emoji(e.emoji):
                raise InputValidationError("ikke en emoji", user_message="That's not an emoji.")
            emojis.append((w.start, e.emoji.strip()))

    edits = ClipEdits(
        start=None if abs(start - clip.start) < 0.01 else round(start, 3),
        end=None if abs(end - clip.end) < 0.01 else round(end, 3),
        word_text=word_text,
        position=body.position,
        size=body.size,
        colors=colors,
        emojis=emojis,
        broll=body.broll,
        crop_x=body.crop_x,
        hook_title=" ".join(body.hook_title.split()),
    )
    clip.edits = edits.to_json()
    clip.cuts = json.dumps(cuts) if cuts else None
    clip.subtitle_style = body.subtitle_style
    clip.status = ClipStatus.RENDERING
    db.commit()
    dispatcher.rerender_clip(job_id, index, body.subtitle_style)
    db.refresh(job)
    return serialize_job(job, settings)
