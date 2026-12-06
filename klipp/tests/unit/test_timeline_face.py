"""Tidslinje (kutt), kameraposisjoner fra ansiktssporing og crop-uttrykk."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.render import face
from core.render.crop import center_crop
from core.render.face import Face, plan_keyframes, track_faces
from core.render.timeline import Timeline
from core.transcribe.base import Word

# ------------------------------------------------------------------ tidslinje


def test_single_timeline():
    t = Timeline.single(10, 20)
    assert t.is_simple and t.duration == 10 and t.start == 10 and t.end == 20
    assert t.to_output(15) == 5 and t.to_output(25) is None


def test_cuts_split_and_map():
    t = Timeline.with_cuts(10, 20, [(12, 13), (15, 16.5), (30, 40)])
    assert t.segments == ((10, 12), (13, 15), (16.5, 20))
    assert t.duration == pytest.approx(7.5)
    assert t.to_output(14) == 3.0
    assert t.to_output(12.5) is None
    assert t.to_output_clamped(12.5) == 2.0  # flyttes til neste segment
    assert t.to_output_clamped(25) == 7.5
    assert t.to_output_clamped(5) == 0.0


def test_cuts_drop_tiny_remainders_and_reject_all():
    t = Timeline.with_cuts(0, 10, [(0.05, 5)])
    assert t.segments == ((5, 10),)
    with pytest.raises(ValueError):
        Timeline.with_cuts(0, 10, [(0, 10)])
    assert Timeline.with_cuts(0, 10, [(5, 3)]).segments == ((0, 10),)


def test_map_words_removes_cut_words_and_retimes():
    t = Timeline.with_cuts(0, 6, [(2, 3)])
    words = [Word("a", 0.5, 1.0), Word("cut", 2.1, 2.8), Word("b", 3.2, 3.6), Word("c", 2.9, 2.95)]
    out = t.map_words(words)
    assert [w.text for w in out] == ["a", "b"]
    assert (out[1].start, out[1].end) == (2.2, 2.6)


# ------------------------------------------------------------------ kameraposisjoner


def _pos(spec):
    """spec: liste av (sekunder, x) → posisjoner med 2 bilder per sekund."""
    out, t = [], 0.0
    for seconds, x in spec:
        for _ in range(int(seconds * 2)):
            out.append((t, x))
            t += 0.5
    return out


def test_keyframes_static_face():
    kf = plan_keyframes(_pos([(6, 0.3)]), src_w=1920, crop_w=606)
    assert kf == [(0.0, int(0.3 * 1920 - 303) // 2 * 2)]


def test_keyframes_jump_between_speakers():
    kf = plan_keyframes(_pos([(4, 0.25), (4, 0.75)]), src_w=1920, crop_w=606)
    assert len(kf) == 2
    assert kf[0][0] == 0.0 and 3.5 <= kf[1][0] <= 4.5
    assert kf[0][1] < kf[1][1]


def test_keyframes_ignore_short_glitches_and_missing():
    pos = _pos([(3, 0.5), (0.5, 0.9), (3, 0.5)])
    pos[2] = (pos[2][0], None)
    assert len(plan_keyframes(pos, src_w=1920, crop_w=606)) == 1


def test_keyframes_short_shot_merged_and_clamped():
    kf = plan_keyframes(_pos([(3, 0.2), (1.2, 0.8), (3, 0.2)]), src_w=1920, crop_w=606)
    assert all(0 <= x <= 1920 - 606 for _, x in kf)
    assert plan_keyframes(_pos([(4, 0.0)]), src_w=1920, crop_w=606) == [(0.0, 0)]
    assert plan_keyframes(_pos([(4, 1.0)]), src_w=1920, crop_w=606)[0][1] == 1314


def test_keyframes_no_faces_or_no_room():
    assert plan_keyframes([(0, None), (0.5, None)], src_w=1920, crop_w=606) == []
    assert plan_keyframes(_pos([(2, 0.5)]), src_w=1080, crop_w=1080) == []


def test_track_faces_picks_largest():
    class Det:
        def detect(self, rgb):
            return [] if rgb == "none" else [Face(0.2, 0.5, 0.1, 0.9), Face(0.7, 0.5, 0.3, 0.8)]

    assert track_faces([(0, "img"), (0.5, "none")], Det()) == [(0, 0.7), (0.5, None)]


# ------------------------------------------------------------------ crop-uttrykk


def test_crop_expression():
    c = center_crop(1920, 1080, 1080, 1920)
    assert c.x_expr() == str(c.x)
    k = c.with_keyframes([(0.0, 100), (4.0, 800), (9.5, 400)])
    assert k.x_expr() == "if(lt(t,4.000),100,if(lt(t,9.500),800,400))"
    assert k.filter() == "crop=w=606:h=1080:x='if(lt(t,4.000),100,if(lt(t,9.500),800,400))':y=0"
    assert c.with_keyframes([(0.0, 200)]).filter() == "crop=w=606:h=1080:x=200:y=0"


# ------------------------------------------------------------------ detektor-oppslag


def test_get_detector_unavailable(monkeypatch, tmp_path):
    face._detector_cache.clear()

    def boom(path, url=face.FACE_MODEL_URL):
        raise OSError("offline")

    monkeypatch.setattr(face, "ensure_face_model", boom)
    assert face.get_detector(tmp_path / "m.tflite") is None
    # resultatet caches
    assert tmp_path / "m.tflite" in face._detector_cache
    face._detector_cache.clear()


def test_ensure_face_model_downloads_once(monkeypatch, tmp_path):
    calls = []

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"model-bytes"

    def fake_open(url, timeout):
        calls.append(url)
        return Resp()

    monkeypatch.setattr(face.urllib.request, "urlopen", fake_open)
    p = tmp_path / "models" / "f.tflite"
    assert face.ensure_face_model(p) == p and p.read_bytes() == b"model-bytes"
    face.ensure_face_model(p)
    assert len(calls) == 1


def test_mediapipe_detector_converts_boxes():
    det = face.MediaPipeDetector.__new__(face.MediaPipeDetector)
    det.min_score = 0.5
    det._local = SimpleNamespace(
        det=SimpleNamespace(
            detect=lambda img: SimpleNamespace(
                detections=[
                    SimpleNamespace(
                        bounding_box=SimpleNamespace(origin_x=80, origin_y=40, width=40, height=60),
                        categories=[SimpleNamespace(score=0.9)],
                    )
                ]
            )
        )
    )
    import numpy as np

    faces = det.detect(np.zeros((180, 320, 3), dtype=np.uint8))
    assert faces == [Face(cx=0.3125, cy=70 / 180, w=0.125, score=0.9)]


def test_cuts_for_removed_words():
    from core.render.timeline import cuts_for_removed_words

    ws = [Word(f"w{i}", i * 1.0, i * 1.0 + 0.8) for i in range(6)]  # pauser på 0,2 s
    cuts = cuts_for_removed_words(ws, [1, 2, 4, 99], clip_start=0, clip_end=6)
    assert cuts == [(0.9, 2.9), (3.9, 4.9)]
    assert cuts_for_removed_words(ws, [0], clip_start=-0.5, clip_end=6) == [(-0.5, 0.9)]
    assert cuts_for_removed_words(ws, [5], clip_start=0, clip_end=6.2) == [(4.9, 6.2)]
    assert cuts_for_removed_words(ws, [], clip_start=0, clip_end=6) == []


def test_keyframes_follow_drift_relative_to_crop():
    # Ansiktet driver 6 % av kildebredden: nok til å flytte et smalt 9:16-utsnitt.
    kf = plan_keyframes(_pos([(4, 0.40), (4, 0.46)]), src_w=1920, crop_w=606)
    assert len(kf) == 2


def test_keyframes_need_enough_hits():
    pos = _pos([(10, None)])
    pos[3] = (pos[3][0], 0.9)  # ett enslig treff (kanskje et bilde på veggen)
    assert plan_keyframes(pos, src_w=1920, crop_w=606) == []


def test_track_faces_sticks_to_previous_face():
    class Det:
        def __init__(self):
            self.n = 0

        def detect(self, rgb):
            self.n += 1
            # To nesten like store ansikter; det høyre er så vidt størst annenhver gang.
            right = 0.31 if self.n % 2 else 0.29
            return [Face(0.25, 0.5, 0.3, 0.9), Face(0.75, 0.5, right, 0.9)]

    xs = [x for _, x in track_faces([(i * 0.5, "img") for i in range(6)], Det())]
    assert len(set(xs)) == 1


def test_find_speaker_prefers_moving_mouth_over_bigger_face():
    import numpy as np

    from core.render.face import find_speaker

    # Venstre ansikt er størst, men det er munnen til det høyre som beveger seg.
    big = Face(0.25, 0.5, 0.20, 0.9, mouth=(0.25, 0.6), eyes=(0.25, 0.45))
    talker = Face(0.75, 0.5, 0.15, 0.9, mouth=(0.75, 0.6), eyes=(0.75, 0.45))

    class Det:
        def detect(self, rgb):
            return [big, talker]

    frames = []
    for i in range(30):
        img = np.full((90, 160, 3), 120, dtype=np.uint8)
        if i % 2:
            img[50:58, 112:128] = 250  # «munnen» åpner og lukker seg
        frames.append((i / 6, img))
    xs = [x for _, x in find_speaker(frames, Det())]
    assert xs and all(x == 0.75 for x in xs[1:])

    # Ingen beveger munnen: største ansikt vinner.
    still = [(i / 6, np.full((90, 160, 3), 120, dtype=np.uint8)) for i in range(12)]
    assert {x for _, x in find_speaker(still, Det())} == {0.25}
