from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

STEPS = [
    "queued",
    "download",
    "probe",
    "extract_audio",
    "transcribe",
    "select",
    "enrich",
    "render",
    "done",
]


class ClipOut(BaseModel):
    index: int
    title: str
    hook: str
    reason: str
    score: float
    start: float
    end: float
    duration: float
    subtitle_style: str
    status: str
    width: int | None
    height: int | None
    video_url: str | None
    thumbnail_url: str | None
    download_url: str | None
    error: str | None = None
    edited: bool = False


class QuoteSlideOut(BaseModel):
    kind: str  # cover | quote | end
    clip: int | None = None
    quote: str | None = None
    image_url: str
    download_url: str


class QuoteCardsOut(BaseModel):
    slides: list[QuoteSlideOut]
    pdf_url: str  # karusell for LinkedIn (dokumentinnlegg)
    zip_url: str  # PNG-er for Instagram


class ErrorOut(BaseModel):
    code: str
    message: str


class JobOut(BaseModel):
    id: str
    status: str
    step: str | None
    steps: list[str] = STEPS
    progress: float
    source_type: str
    source: str | None
    title: str | None
    duration_seconds: float | None
    subtitle_style: str
    visual_mode: bool = False
    created_at: datetime
    finished_at: datetime | None
    error: ErrorOut | None
    clips: list[ClipOut]
    quote_cards: QuoteCardsOut | None = None


class WordOut(BaseModel):
    text: str
    start: float
    end: float


class ClipTranscriptOut(BaseModel):
    words: list[WordOut]
    removed: list[int]


class EditIn(BaseModel):
    removed: list[int] = Field(default_factory=list, max_length=5000)
    subtitle_style: Literal["bold", "clean", "karaoke"] | None = None


class RerenderIn(BaseModel):
    subtitle_style: Literal["bold", "clean", "karaoke"]
