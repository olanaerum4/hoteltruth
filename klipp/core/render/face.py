"""Ansiktssentrert 9:16-beskjæring.

1. Henter bilder fra klippet (6 per sekund, 960 px brede) med ffmpeg, ett om gangen.
2. Finner ansikter med MediaPipe Face Detector (BlazeFace full range, som også finner
   ansikter et stykke unna kamera, f.eks. en taler på en scene).
3. Følger hvert ansikt over tid og måler hvor mye munnen beveger seg (minus bevegelsen
   rundt øynene, så kamerabevegelse ikke teller). Den som snakker får utsnittet;
   ansiktsstørrelse avgjør når ingen tydelig snakker.
4. Glatter posisjonene og lager «kameraposisjoner»: utsnittet står stille og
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
    "blaze_face_full_range/float16/1/blaze_face_full_range.tflite"
)
SAMPLE_FPS = 6.0  # tett nok til å se leppebevegelser
SAMPLE_WIDTH = 960  # så munnen er stor nok til å måle også på små ansikter
DECISION_STEP = 0.5  # sekunder mellom hver avgjørelse om hvem som er i bildet
DECISION_WINDOW = 1.5  # sekunder med munnbevegelse hver avgjørelse ser på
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
    # Munn og midt mellom øynene (0–1), når detektoren gir nøkkelpunkter.
    mouth: tuple[float, float] | None = None
    eyes: tuple[float, float] | None = None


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
            kp = getattr(d, "keypoints", None) or []
            # BlazeFace: 0 høyre øye, 1 venstre øye, 2 nesetipp, 3 munn, 4–5 ører
            mouth = (kp[3].x, kp[3].y) if len(kp) > 3 else None
            eyes = ((kp[0].x + kp[1].x) / 2, (kp[0].y + kp[1].y) / 2) if len(kp) > 1 else None
            faces.append(
                Face(
                    cx=(box.origin_x + box.width / 2) / w,
                    cy=(box.origin_y + box.height / 2) / h,
                    w=box.width / w,
                    score=float(score),
                    mouth=mouth,
                    eyes=eyes,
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


@dataclass
class _Track:
    cx: float
    cy: float
    w: float
    last: int  # bildenummer sist sett


def _patch_diff(a: Any, b: Any, x: float, y: float, half_w: int, half_h: int) -> float:
    """Gjennomsnittlig forskjell (0–255) i et lite område rundt (x, y) mellom to gråbilder."""
    h, w = a.shape
    px, py = round(x * w), round(y * h)
    x0, x1 = max(0, px - half_w), min(w, px + half_w + 1)
    y0, y1 = max(0, py - half_h), min(h, py + half_h + 1)
    if x1 - x0 < 3 or y1 - y0 < 3:
        return 0.0
    pa = a[y0:y1, x0:x1].astype("int16")
    pb = b[y0:y1, x0:x1].astype("int16")
    return float(abs(pa - pb).mean())


def mouth_activity(prev: Any, cur: Any, face: Face) -> float:
    """Hvor mye munnen beveget seg siden forrige bilde, minus halve bevegelsen rundt øynene.

    Å trekke fra øynene demper kamerabevegelse og et ansikt som går gjennom bildet.
    Bare halvparten, fordi blunking og hodebevegelser hos den som snakker ellers ville
    spist opp signalet.
    """
    if face.mouth is None:
        return 0.0
    w = cur.shape[1]
    face_px = face.w * w
    half_w, half_h = max(2, round(face_px * 0.3)), max(2, round(face_px * 0.18))
    mouth = _patch_diff(prev, cur, *face.mouth, half_w, half_h)
    if face.eyes is None:
        return mouth
    eyes = _patch_diff(prev, cur, *face.eyes, half_w, half_h)
    return max(0.0, mouth - 0.5 * eyes)


def find_speaker(
    frames: Iterable[tuple[float, Any]], detector: FaceDetector
) -> list[tuple[float, float | None]]:
    """(tid, x 0–1 for den som snakker) hvert `DECISION_STEP` sekund.

    Ansikter følges fra bilde til bilde. For hvert vindu får hvert ansikt poeng for
    munnbevegelse (60 %) og størrelse (40 %), relativt til de andre i vinduet. Uten
    tydelig munnbevegelse vinner største ansikt. Den vi fulgte sist får et lite fortrinn.
    """
    tracks: list[_Track] = []
    # (tid, spor, x, størrelse, munnbevegelse eller None)
    obs: list[tuple[float, int, float, float, float | None]] = []
    prev_gray: Any = None
    prev_seen: dict[int, int] = {}
    times: list[float] = []
    for i, (t, rgb) in enumerate(frames):
        times.append(t)
        gray = rgb.mean(axis=2) if getattr(rgb, "ndim", 0) == 3 else None
        seen: dict[int, int] = {}
        for f in detector.detect(rgb):
            # Koble til nærmeste spor som ble sett nylig.
            best, best_d = -1, 1e9
            for k, tr in enumerate(tracks):
                d = abs(f.cx - tr.cx) + abs(f.cy - tr.cy) * 0.56
                if i - tr.last <= 3 and d < max(f.w, tr.w) * 0.8 and d < best_d and k not in seen:
                    best, best_d = k, d
            if best < 0:
                tracks.append(_Track(f.cx, f.cy, f.w, i))
                best = len(tracks) - 1
            else:
                tracks[best] = _Track(f.cx, f.cy, f.w, i)
            seen[best] = i
            act = None
            if gray is not None and prev_gray is not None and prev_seen.get(best) == i - 1:
                act = mouth_activity(prev_gray, gray, f)
            obs.append((t, best, f.cx, f.w * f.score, act))
        prev_gray, prev_seen = gray, seen
    if not times:
        return []

    out: list[tuple[float, float | None]] = []
    chosen: int | None = None
    t = times[0]
    end = times[-1]
    while t <= end + 1e-6:
        lo, hi = t - DECISION_WINDOW / 2, t + DECISION_WINDOW / 2
        per: dict[int, list[tuple[float, float, float | None]]] = {}
        for ot, k, x, size, act in obs:
            if lo <= ot < hi:
                per.setdefault(k, []).append((x, size, act))
        if not per:
            out.append((t, None))
            t += DECISION_STEP
            continue
        sizes = {k: statistics.mean(v[1] for v in vals) for k, vals in per.items()}
        acts = {
            k: statistics.mean(a for _, _, a in vals if a is not None)
            if any(a is not None for _, _, a in vals)
            else 0.0
            for k, vals in per.items()
        }
        max_size = max(sizes.values()) or 1.0
        max_act = max(acts.values())
        talking = max_act >= 1.5  # under det er det bare støy
        score = {}
        for k in per:
            s = sizes[k] / max_size
            if talking:
                s = 0.4 * s + 0.6 * acts[k] / max_act
            if k == chosen:
                s += 0.15
            score[k] = s
        chosen = max(score, key=lambda k: score[k])
        out.append((t, statistics.median(x for x, _, _ in per[chosen])))
        t += DECISION_STEP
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
