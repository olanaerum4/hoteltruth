import pytest

from core.audio import extract_audio
from core.errors import TranscriptionError
from core.probe import probe, probe_duration
from core.transcribe.fake import FakeTranscriber

pytestmark = pytest.mark.integration


def test_probe_real_file(sample_video):
    info = probe(sample_video)
    assert (info.width, info.height) == (640, 360)
    assert info.has_audio
    assert info.duration == pytest.approx(60, abs=0.2)


def test_extract_audio(sample_video, tmp_path):
    wav = extract_audio(sample_video, tmp_path / "audio.wav")
    assert wav.exists()
    assert probe_duration(wav) == pytest.approx(60, abs=0.2)
    t = FakeTranscriber().transcribe(wav)
    assert t.words[-1].end <= 60


def test_extract_audio_bad_input(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"garbage")
    with pytest.raises(TranscriptionError):
        extract_audio(bad, tmp_path / "a.wav")
    assert not (tmp_path / "a.wav").exists()


@pytest.mark.real_models
def test_real_whisper_on_synthetic_speech(sample_video, tmp_path):
    from core.transcribe.whisper import FasterWhisperTranscriber

    wav = extract_audio(sample_video, tmp_path / "audio.wav")
    t = FasterWhisperTranscriber(model="tiny", device="cpu", language="en").transcribe(wav)
    text = " ".join(w.text.lower() for w in t.words)
    assert "salt" in text
    assert all(b.start >= a.start for a, b in zip(t.words, t.words[1:], strict=False))
