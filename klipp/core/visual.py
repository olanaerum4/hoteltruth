"""Visuell modus: Gemini ser videoen, ikke bare transkripsjonen.

Nyttig for gaming, vlogger og annet der det viktigste skjer på skjermen uten at
det sies høyt. Videoen skaleres ned (360p, 1 bilde/s, uten lyd) før den lastes
opp til Gemini Files API, så både opplasting og tokenforbruk holdes lavt.
Valget av øyeblikk bruker ellers samme prompt, validering og revisjon som tekstmodus.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from core import ffmpeg
from core.config import Settings
from core.errors import LLMError, TransientLLMError
from core.llm.budget import LLMBudget
from core.llm.client import GeminiClient
from core.llm.select import select_moments
from core.llm.validate import Moment
from core.transcribe.base import Transcript

log = logging.getLogger("klipp.visual")

PROXY_HEIGHT = 360
PROXY_FPS = 1

VISUAL_INSTRUCTIONS = """# Visual mode
You also get the video itself (one frame per second, low resolution, no audio; the
transcript is the audio). Use what you see:
- Prefer moments where something visually striking happens: a reaction, a reveal, a
  fail, a win, a funny situation, action in a game, a before/after.
- A moment can be great even when the words alone are unremarkable, if the picture
  carries it. Mention what happens on screen in `reason`.
- Avoid moments where the screen is static, black, a title card or a slide full of text.
Clip boundaries are still given as line IDs from the transcript."""


def make_proxy(source: Path, dest: Path, *, threads: int = 0) -> Path:
    """Liten, lydløs versjon av videoen for opplasting."""
    if dest.is_file() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".tmp.mp4")
    ffmpeg.run(
        [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-v",
            "error",
            "-i",
            source,
            "-vf",
            f"fps={PROXY_FPS},scale=-2:{PROXY_HEIGHT}",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "32",
            "-threads",
            str(threads),
            tmp,
        ],
        timeout=1800,
    )
    tmp.replace(dest)
    return dest


def upload_video(
    sdk: Any,
    path: Path,
    *,
    timeout: float = 600,
    poll: float = 3.0,
    sleep: Callable[[float], None] = time.sleep,
) -> Any:
    """Laster opp til Gemini Files API og venter til filen er klar (ACTIVE)."""
    from google.genai import types

    f = sdk.files.upload(file=str(path), config=types.UploadFileConfig(mime_type="video/mp4"))
    waited = 0.0
    while _state(f) == "PROCESSING":
        if waited >= timeout:
            raise TransientLLMError("Gemini brukte for lang tid på å behandle videoen")
        sleep(poll)
        waited += poll
        f = sdk.files.get(name=f.name)
    if _state(f) != "ACTIVE":
        raise LLMError(f"Gemini kunne ikke behandle videoen (state={_state(f)})")
    return f


def _state(f: Any) -> str:
    state = getattr(f, "state", None)
    return str(getattr(state, "name", state) or "ACTIVE")


def _sdk(settings: Settings) -> Any:
    from google import genai
    from google.genai import types

    if settings.gemini_api_key is None:
        raise LLMError(
            "GEMINI_API_KEY mangler", user_message="Visual mode is not available right now."
        )
    return genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(timeout=600_000),
    )


def select_moments_visual(
    transcript: Transcript,
    source: Path,
    job_dir: Path,
    settings: Settings,
    budget: LLMBudget,
    *,
    sdk: Any = None,
    sleep: Callable[[float], None] = time.sleep,
) -> list[Moment]:
    from google.genai import types

    sdk = sdk or _sdk(settings)
    proxy = make_proxy(source, job_dir / "visual" / "proxy.mp4", threads=settings.ffmpeg_threads)
    uploaded = upload_video(sdk, proxy, sleep=sleep)
    log.info("video uploaded to gemini", extra={"bytes": proxy.stat().st_size})
    try:
        part = types.Part(
            file_data=types.FileData(file_uri=uploaded.uri, mime_type="video/mp4"),
            video_metadata=types.VideoMetadata(fps=PROXY_FPS),
        )
        client = GeminiClient(
            api_key=None,
            model=settings.gemini_model,
            thinking_level=settings.gemini_thinking_level,
            sdk_client=sdk,
            media_parts=[part],
        )
        s = settings
        return select_moments(
            transcript,
            client,
            budget,
            count=s.clip_count,
            min_seconds=s.clip_min_seconds,
            max_seconds=s.clip_max_seconds,
            # Hver revisjon sender videoen på nytt, så hold antallet nede.
            max_revisions=min(1, s.llm_max_revisions),
            max_output_tokens=s.llm_max_output_tokens,
            # Hele videoen i ett kall: Gemini har stor kontekst, og videoen kan ikke deles opp her.
            chunk_seconds=max(s.llm_chunk_seconds, transcript.duration + 60),
            overlap_seconds=0,
            extra_instructions=VISUAL_INSTRUCTIONS,
        )
    finally:
        try:
            sdk.files.delete(name=uploaded.name)
        except Exception as exc:  # opprydding skal aldri felle jobben
            log.warning("could not delete gemini file", extra={"error": str(exc)})
