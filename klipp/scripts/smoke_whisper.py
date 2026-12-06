"""Røyktest: ekte transkribering i Docker-bildet (fanger pakke-konflikter).

Lager tre sekunder med en tone og kjører den innebygde Whisper-modellen på den.
En tone inneholder ingen tale, så «ingen tale» er forventet svar; alle andre
feil betyr at transkriberingen er ødelagt.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.errors import TranscriptionError
from core.transcribe.whisper import FasterWhisperTranscriber

wav = Path(tempfile.mkdtemp()) / "tone.wav"
subprocess.run(
    [
        *("ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=300:duration=3"),
        *("-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)),
    ],
    check=True,
)
model = os.environ.get("WHISPER_MODEL", "small")
try:
    FasterWhisperTranscriber(model=model).transcribe(wav)
except TranscriptionError as exc:
    if "ingen tale" not in str(exc):
        raise
print(f"whisper {model} ok")
