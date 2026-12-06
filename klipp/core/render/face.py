"""Ansiktssentrert 9:16-beskjæring.

1. Henter små bilder fra klippet (2 per sekund, 480 px brede) med ffmpeg, ett om gangen.
2. Finner ansikter med MediaPipe Face Detector (BlazeFace). Største ansikt vinner,
   men ansiktet vi fulgte sist foretrekkes når to er omtrent like store.
3. Glatter posisjonene og lager «kameraposisjoner»: utsnittet står stille og
   hopper bare når ansiktet har flyttet seg tydelig i over ett sekund (som et
   klipp mellom to talere). Det ser roligere ut enn en kontinuerlig panorering.

Finnes ikke MediaPipe eller modellfilen, eller ingen ansikter, brukes senterbeskjæring.
"""

from __future__ import annotations

import atexit
import logging
import statistics
import subprocess
import threading
import urllib.request
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from core import ffmpeg
from core.errors import RenderError
from core.storage import atomic_path

log = logging.getLogger("klipp.face")

FACE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_detector/"
    "blaze_face_short_range/float16/1/blaze_face_short_range.tflite"
)
SAMPLE_FPS = 2.0
SAMPLE_WIDTH = 480
# Under denne andelen bilder med ansikt stoler vi ikke på treffene (kan være feil), og
# bruker senter i stedet.
MIN_HIT_RATIO = 0.2
# Utsnittet flyttes når ansiktet har drevet så stor andel av *utsnittets* bredde.
JUMP_OF_CROP = 0.15


@dataclass(frozen=True)
class Face:
    cx: float  # senter, 0–1 av bildebredden
    cy: float
    w: float  # bredde, 0–1
    score: float


class FaceDetector(Protocol):
    def detect(self, rgb: Any) -> list[Face]: ...


class MediaPipeDetector:
    """Tråd-sikker innpakning: MediaPipe-detektoren deles ikke mellom tråder."""

    def __init__(self, model_path: Path, min_score: float = 0.5) -> None:
        self.model_path = model_path
        self.min_score = min_score
        self._local = threading.local()

    def _detector(self) -> Any:
        det = getattr(self._local, "det", None)
        if det is None:
            from mediapipe.tasks.python import BaseOptions, vision

            det = vision.FaceDetector.create_from_options(
                vision.FaceDetectorOptions(
                    base_options=BaseOptions(model_asset_path=str(self.model_path)),
                    min_detection_confidence=self.min_score,
                )
            )
            self._local.det = det
            atexit.register(det.close)  # unngår støy fra MediaPipe når prosessen avslutter
        return det

    def detect(self, rgb: Any) -> list[Face]:
        import mediapipe as mp

        h, w = rgb.shape[:2]
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        faces = []
        for d in self._detector().detect(image).detections:
            box = d.bounding_box
            score = d.categories[0].score if d.categories else 0.0
            faces.append(
                Face(
                    cx=(box.origin_x + box.width / 2) / w,
                    cy=(box.origin_y + box.height / 2) / h,
                    w=box.width / w,
                    score=float(score),
                )
            )
        return faces


def ensure_face_model(path: Path, url: str = FACE_MODEL_URL) -> Path:
    """Laster ned modellfilen (~230 kB) første gang."""
    if path.exists() and path.stat().st_size > 0:
        return path
    log.info("downloading face model", extra={"path": str(path)})
    with atomic_path(path) as tmp, urllib.request.urlopen(url, timeout=60) as resp:  # noqa: S310
        tmp.write_bytes(resp.read())
    return path


_detector_lock = threading.Lock()
_detector_cache: dict[Path, FaceDetector | None] = {}


def get_detector(model_path: Path) -> FaceDetector | None:
    """MediaPipe-detektor, eller None hvis den ikke er tilgjengelig her."""
    with _detector_lock:
        if model_path in _detector_cache:
            return _detector_cache[model_path]
        detector: FaceDetector | None = None
        try:
            import mediapipe  # noqa: F401

            ensure_face_model(model_path)
            detector = MediaPipeDetector(model_path)
        except Exception as exc:  # mediapipe mangler, nedlasting feilet, libEGL mangler …
            log.warning("face detection unavailable, using center crop", extra={"error": str(exc)})
        _detector_cache[model_path] = detector
        return detector


def sample_frames(
    source: Path,
    start: float,
    end: float,
    *,
    fps: float = SAMPLE_FPS,
    width: int = SAMPLE_WIDTH,
    src_size: tuple[int, int],
) -> Iterator[tuple[float, Any]]:
    """Små RGB-bilder (numpy) med tidspunkt i kildetid, ett om gangen (lite minne)."""
    import numpy as np

    sw, sh = src_size
    height = max(2, round(width * sh / sw / 2) * 2)
    cmd = [
        ffmpeg.binary("ffmpeg"),
        "-nostdin",
        "-v",
        "error",
        "-ss",
        f"{start:.3f}",
        "-i",
        str(source),
        "-t",
        f"{end - start:.3f}",
        "-vf",
        f"fps={fps},scale={width}:{height}",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-",
    ]
    size = width * height * 3
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdout is not None and proc.stderr is not None
    i = 0
    try:
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            yield start + i / fps, np.frombuffer(buf, dtype=np.uint8).reshape(height, width, 3)
            i += 1
        try:
            code = proc.wait(timeout=max(120.0, (end - start) * 4))
        except subprocess.TimeoutExpired as exc:
            raise RenderError("ffmpeg brukte for lang tid på bildeuttrekk") from exc
        if code != 0:
            err = proc.stderr.read().decode(errors="replace")[-500:]
            raise RenderError(f"bildeuttrekk feilet: {err}")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        proc.stdout.close()
        proc.stderr.close()


def track_faces(
    frames: Iterable[tuple[float, Any]], detector: FaceDetector
) -> list[tuple[float, float | None]]:
    """(tid, ansiktssenter x 0–1) per bilde.

    Største ansikt teller, men ansiktet nærmest det forrige får et lite fortrinn, så
    utsnittet ikke hopper fram og tilbake mellom to omtrent like store ansikter.
    """
    out: list[tuple[float, float | None]] = []
    prev: float | None = None
    for t, rgb in frames:
        faces = detector.detect(rgb)

        def weight(f: Face, prev: float | None = prev) -> float:
            near = 1.0 if prev is None else 1.0 + 0.3 * max(0.0, 1.0 - abs(f.cx - prev) / 0.15)
            return f.w * f.score * near

        best = max(faces, key=weight, default=None)
        if best is not None:
            prev = best.cx
        out.append((t, best.cx if best else None))
    return out


def plan_keyframes(
    positions: Sequence[tuple[float, float | None]],
    *,
    src_w: int,
    crop_w: int,
    jump_threshold: float | None = None,
    hold_seconds: float = 1.0,
    min_shot_seconds: float = 1.5,
) -> list[tuple[float, int]]:
    """Gjør ansiktsposisjoner om til (kildetid, crop-x) der utsnittet står stille mellom hopp.

    Tom liste betyr «ingen (sikre) ansikter funnet» (bruk senter). `jump_threshold` er
    andel av kildebredden; standard er `JUMP_OF_CROP` av utsnittets bredde.
    """
    known = [(t, x) for t, x in positions if x is not None]
    if not known or crop_w >= src_w or len(known) < MIN_HIT_RATIO * len(positions):
        return []
    if jump_threshold is None:
        jump_threshold = JUMP_OF_CROP * crop_w / src_w
    # Fyll hull med nærmeste kjente posisjon, og median-glatt (fjerner enkeltfeil).
    filled: list[tuple[float, float]] = []
    for t, x in positions:
        if x is None:
            x = min(known, key=lambda k: abs(k[0] - t))[1]
        filled.append((t, x))
    xs = [x for _, x in filled]
    smooth = [
        (filled[i][0], statistics.median(xs[max(0, i - 2) : i + 3])) for i in range(len(filled))
    ]

    shots: list[tuple[float, list[float]]] = [(smooth[0][0], [smooth[0][1]])]
    pending: tuple[float, list[float]] | None = None
    for t, x in smooth[1:]:
        cur = statistics.median(shots[-1][1])
        if abs(x - cur) > jump_threshold:
            if pending is None:
                pending = (t, [x])
            else:
                pending[1].append(x)
            if t - pending[0] >= hold_seconds:
                shots.append(pending)
                pending = None
        else:
            if pending is not None:
                shots[-1][1].extend(pending[1])
                pending = None
            shots[-1][1].append(x)
    if pending is not None:
        shots[-1][1].extend(pending[1])

    # Slå sammen for korte skudd med forrige.
    merged: list[tuple[float, list[float]]] = []
    for i, (t, vals) in enumerate(shots):
        nxt = shots[i + 1][0] if i + 1 < len(shots) else smooth[-1][0] + 1 / SAMPLE_FPS
        if merged and nxt - t < min_shot_seconds:
            merged[-1][1].extend(vals)
        else:
            merged.append((t, list(vals)))

    keyframes: list[tuple[float, int]] = []
    for t, vals in merged:
        cx = statistics.median(vals) * src_w
        x = int(min(max(cx - crop_w / 2, 0), src_w - crop_w)) // 2 * 2
        if not keyframes or keyframes[-1][1] != x:
            keyframes.append((round(t, 3), x))
    return keyframes
