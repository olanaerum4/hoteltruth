"""Hjelpere for å lage testmedier med ffmpeg (og espeak-ng hvis tilgjengelig)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

SCRIPT = (
    "Here is the one thing nobody tells you about learning to cook. "
    "You do not need expensive knives. You need one sharp knife and the patience to use it. "
    "When I started, I bought a whole set and used exactly one of them. "
    "The secret is salt. Salt your pasta water until it tastes like the sea. "
    "That single change made my food taste like a restaurant overnight. "
    "Now let me tell you a quick story. My grandmother never measured anything. "
    "She cooked by smell and by sound, and her bread was perfect every single time. "
    "So here is my practical tip. Taste your food at every step, not just at the end. "
    "If you remember one thing from this video, remember that. Taste as you go. "
    "Thanks for watching, and do not forget to subscribe for more cooking tips."
)


def has_espeak() -> bool:
    return shutil.which("espeak-ng") is not None


def make_speech_wav(path: Path, text: str = SCRIPT) -> None:
    if has_espeak():
        subprocess.run(
            ["espeak-ng", "-s", "150", "-w", str(path), text], check=True, capture_output=True
        )
    else:  # fallback: en tone (whisper mockes uansett i standardkjøringen)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=30",
                str(path),
            ],
            check=True,
        )


def make_test_video(
    path: Path,
    *,
    seconds: float = 60,
    width: int = 640,
    height: int = 360,
    speech: bool = True,
    audio: bool = True,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size={width}x{height}:rate=25:duration={seconds}",
    ]
    if audio:
        if speech:
            wav = path.with_suffix(".speech.wav")
            make_speech_wav(wav)
            cmd += ["-i", str(wav), "-af", f"apad=whole_dur={seconds}"]
        else:
            cmd += ["-f", "lavfi", "-i", f"sine=frequency=300:duration={seconds}"]
    cmd += ["-t", str(seconds), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    if audio:
        cmd += ["-c:a", "aac", "-shortest"] if not speech else ["-c:a", "aac"]
    cmd += [str(path)]
    subprocess.run(cmd, check=True)
    if audio and speech:
        path.with_suffix(".speech.wav").unlink(missing_ok=True)
    return path
