"""Local speech tests use fabricated bytes and an isolated process stub."""
import subprocess
import wave
from pathlib import Path

import pytest

from donna.speech import WhisperSpeech, SpeechError, MAX_AUDIO_BYTES, MAX_SECONDS


@pytest.fixture
def speech(tmp_path, monkeypatch):
    model = tmp_path / "test-model.bin"
    model.touch()
    monkeypatch.setattr("donna.speech.shutil.which", lambda name: f"/fake/{name}")
    return WhisperSpeech(model)


def _fake_run(calls, *, seconds=1, transcript=b"Call Alex tomorrow.", silence=False):
    def run(argv, *, timeout, cwd):
        calls.append((argv, timeout, cwd))
        if argv[0].endswith("ffmpeg"):
            with wave.open(argv[-1], "wb") as f:
                f.setnchannels(1)
                f.setsampwidth(2)
                f.setframerate(16000)
                f.writeframes((b"\0\0" if silence else b"\0\x01") * 16000 * seconds)
        else:
            Path(argv[-1] + ".txt").write_bytes(transcript)
    return run


@pytest.mark.asyncio
async def test_offline_pipeline_bounded_invocations_and_cleanup(speech, monkeypatch):
    calls = []
    monkeypatch.setattr(speech, "_run", _fake_run(calls))
    assert await speech.transcribe(b"OggSfake") == "Call Alex tomorrow."
    (ff, ff_timeout, cwd), (whisper, whisper_timeout, _) = calls
    assert ff[ff.index("-protocol_whitelist")+1] == "file"
    assert ff[ff.index("-t")+1] == str(MAX_SECONDS + 1)
    assert ff_timeout == 20 and whisper_timeout == 180
    assert "-ng" in whisper and whisper[whisper.index("-t")+1] == "2"
    assert whisper[whisper.index("-l")+1] == "auto"
    assert not cwd.exists()


@pytest.mark.parametrize("payload", [b"", b"bad", b"URL!", b"OggS" + b"x" * MAX_AUDIO_BYTES])
def test_invalid_input_rejected_before_process(speech, monkeypatch, payload):
    monkeypatch.setattr(speech, "_run", lambda *a, **kw: pytest.fail("started decoder"))
    with pytest.raises(SpeechError):
        speech.transcribe_sync(payload)


def test_decoded_duration_checked(speech, monkeypatch):
    calls = []
    monkeypatch.setattr(speech, "_run", _fake_run(calls, seconds=MAX_SECONDS+1))
    with pytest.raises(SpeechError, match="duration"):
        speech.transcribe_sync(b"OggSfake")
    assert len(calls) == 1 and not calls[0][2].exists()


def test_concurrent_transcription_refused(speech):
    assert speech._lock.acquire(blocking=False)
    try:
        with pytest.raises(SpeechError, match="busy"):
            speech.transcribe_sync(b"OggSfake")
    finally:
        speech._lock.release()


def test_timeout_does_not_leak_subprocess_details(speech, monkeypatch):
    def fail(*a, **kw):
        raise subprocess.TimeoutExpired("private path", 20, output=b"sensitive")
    monkeypatch.setattr("donna.speech.subprocess.run", fail)
    with pytest.raises(SpeechError, match="processing failed") as err:
        speech.transcribe_sync(b"OggSfake")
    assert "private" not in str(err.value)
    assert not speech._lock.locked()


def test_local_output_bound(speech, monkeypatch):
    monkeypatch.setattr(speech, "_run", _fake_run([], transcript=b"x"*17_000))
    with pytest.raises(SpeechError, match="output limit"):
        speech.transcribe_sync(b"OggSfake")


def test_multilingual_transcript_keeps_text(speech, monkeypatch):
    monkeypatch.setattr(speech, "_run", _fake_run([], transcript="فردا برای خرید می‌روم".encode()))
    assert speech.transcribe_sync(b"OggSfake") == "فردا برای خرید می‌روم"


def test_missing_model_and_invalid_language(tmp_path, monkeypatch):
    monkeypatch.setattr("donna.speech.shutil.which", lambda _: None)
    with pytest.raises(SpeechError, match="model"):
        WhisperSpeech(tmp_path / "missing.bin")
    model = tmp_path / "model.bin"
    model.touch()
    with pytest.raises(SpeechError, match="language"):
        WhisperSpeech(model, language="../bad")
    with pytest.raises(SpeechError, match="Install"):
        WhisperSpeech(model)


def test_digital_silence_skips_inference(speech, monkeypatch):
    calls = []
    monkeypatch.setattr(speech, "_run", _fake_run(calls, silence=True))
    assert speech.transcribe_sync(b"OggSfake") == ""
    assert len(calls) == 1
