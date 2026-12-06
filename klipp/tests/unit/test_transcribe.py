from types import SimpleNamespace

import pytest

from core.config import Settings
from core.errors import TranscriptionError
from core.transcribe import get_transcriber
from core.transcribe.base import Transcript, Word, normalize_words
from core.transcribe.fake import FakeTranscriber, fake_transcript
from core.transcribe.whisper import FasterWhisperTranscriber


def test_normalize_words():
    words = [Word(" b", 1.0, 1.5), Word("a", 0.0, 1.2), Word("  ", 2, 3), Word("c", 1.4, 1.3)]
    out = normalize_words(words)
    assert [w.text for w in out] == ["a", "b", "c"]
    assert out[1].start == 1.2  # ikke overlapp
    assert all(w.end >= w.start for w in out)
    assert all(out[i].start >= out[i - 1].end for i in range(1, len(out)))


def test_fake_transcript_roundtrip(tmp_path):
    t = fake_transcript(60)
    assert t.words[0].start == 0.5
    assert t.words[-1].end < 60
    assert all(s.text.endswith((".", "!", "?")) for s in t.segments)
    p = tmp_path / "t.json"
    p.write_text(t.to_json())
    assert Transcript.load(p) == t


class FakeModel:
    def __init__(self, segments, language="en", duration=10.0, raise_exc=None):
        self.segments = segments
        self.info = SimpleNamespace(language=language, duration=duration)
        self.raise_exc = raise_exc
        self.kwargs = None

    def transcribe(self, path, **kwargs):
        self.kwargs = kwargs
        if self.raise_exc:
            raise self.raise_exc
        return iter(self.segments), self.info


def _seg(text, words):
    return SimpleNamespace(
        text=text,
        words=[SimpleNamespace(word=w, start=s, end=e, probability=0.9) for w, s, e in words],
    )


def _silent_wav(tmp_path):
    import wave

    path = tmp_path / "a.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 1600)
    return path


def test_faster_whisper_mapping(tmp_path):
    model = FakeModel(
        [
            _seg(" Hello world.", [(" Hello", 0.1, 0.5), (" world.", 0.5, 0.9)]),
            _seg(" ", []),
            _seg(" Again.", [(" Again.", 1.2, 1.6)]),
        ],
        language="no",
    )
    tr = FasterWhisperTranscriber(model="tiny", language="no", loader=lambda *a: model)
    t = tr.transcribe(_silent_wav(tmp_path))
    assert t.language == "no"
    assert [s.text for s in t.segments] == ["Hello world.", "Again."]
    assert t.words[0] == Word("Hello", 0.1, 0.5, 0.9)
    assert model.kwargs["word_timestamps"] is True
    assert model.kwargs["language"] == "no"


def test_faster_whisper_no_speech(tmp_path):
    tr = FasterWhisperTranscriber(loader=lambda *a: FakeModel([]))
    with pytest.raises(TranscriptionError, match="ingen tale"):
        tr.transcribe(_silent_wav(tmp_path))


def test_faster_whisper_crash(tmp_path):
    tr = FasterWhisperTranscriber(
        loader=lambda *a: FakeModel([], raise_exc=RuntimeError("cuda oom"))
    )
    with pytest.raises(TranscriptionError, match="cuda oom"):
        tr.transcribe(_silent_wav(tmp_path))


def test_model_cache(monkeypatch):
    import sys

    from core.transcribe import whisper

    created = []

    class WM:
        def __init__(self, name, device, compute_type):
            created.append(name)

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=WM))
    monkeypatch.setattr(whisper, "_models", {})
    a = whisper._load_model("tiny", "cpu", "int8")
    b = whisper._load_model("tiny", "cpu", "int8")
    assert a is b and created == ["tiny"]


def test_model_released_after_use_when_asked(tmp_path, monkeypatch):
    from core.transcribe import whisper

    cache = {("tiny", "cpu", "int8"): object()}
    monkeypatch.setattr(whisper, "_models", cache)

    class Model:
        def transcribe(self, audio, **kw):
            return iter([]), SimpleNamespace(language="en", duration=0.0)

    tr = FasterWhisperTranscriber(loader=lambda *a: Model(), keep_loaded=False)
    with pytest.raises(TranscriptionError):
        tr.transcribe(_silent_wav(tmp_path))  # ingen tale, men modellen skal slippes likevel
    assert cache == {}
    assert get_transcriber(Settings(_env_file=None, whisper_keep_loaded=False)).keep_loaded is False


def test_get_transcriber():
    assert isinstance(
        get_transcriber(Settings(_env_file=None, transcriber_backend="fake")), FakeTranscriber
    )
    t = get_transcriber(Settings(_env_file=None, whisper_model="base", whisper_language="nb"))
    assert isinstance(t, FasterWhisperTranscriber) and t.model_name == "base" and t.language == "nb"


def test_whisper_gets_decoded_audio_not_a_path(tmp_path):
    # PyAV 19 brøt faster-whisper sin egen fil-lesing; vi gir lyden direkte.
    import wave

    import numpy as np

    from core.errors import TranscriptionError
    from core.transcribe.whisper import FasterWhisperTranscriber, load_wav_16k_mono

    wav = tmp_path / "audio.wav"
    samples = (np.sin(np.linspace(0, 200, 16000)) * 16000).astype("<i2")
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(samples.tobytes())

    audio = load_wav_16k_mono(wav)
    assert audio.dtype == np.float32 and audio.shape == (16000,)
    assert audio.min() >= -1.0 and audio.max() <= 1.0

    seen = {}

    class Model:
        def transcribe(self, audio, **kw):
            seen["audio"] = audio
            return iter([]), type("Info", (), {"language": "en", "duration": 1.0})()

    t = FasterWhisperTranscriber(loader=lambda *a: Model())
    # Ingen tale i testlyden, så transkriberingen feiler; vi sjekker bare hva modellen fikk.
    with pytest.raises(TranscriptionError):
        t.transcribe(wav)
    assert isinstance(seen["audio"], np.ndarray)


def test_wrong_wav_format_is_reported(tmp_path):
    import wave

    from core.errors import TranscriptionError
    from core.transcribe.whisper import load_wav_16k_mono

    wav = tmp_path / "stereo.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(b"\x00" * 400)
    with pytest.raises(TranscriptionError):
        load_wav_16k_mono(wav)
