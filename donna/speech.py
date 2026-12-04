"""Opt-in offline speech transcription for Telegram Ogg/Opus voice notes."""
from __future__ import annotations

import asyncio
from array import array
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import sys
import threading
import wave


MAX_AUDIO_BYTES = 8_000_000
MAX_SECONDS = 120
MAX_TRANSCRIPT_BYTES = 16_384

# Limit accidental or malicious oversized input before it reaches external decoders.
# The container and local-file-only protocol are fixed; never interpret a URL or
# command supplied by the user. Model paths come exclusively from operator config.
class SpeechError(RuntimeError):
    """Safe, generic failure; no input text, paths or subprocess output."""


class WhisperSpeech:
    """Bounded whisper.cpp adapter; no API requests or runtime downloads."""

    def __init__(self, model_path: str | Path, language: str = "auto"):
        self.model_path = Path(model_path).expanduser().resolve()
        if not self.model_path.is_file():
            raise SpeechError("Configured Whisper model is unavailable.")
        if not re.fullmatch(r"(?:auto|[a-z]{2})", language):
            raise SpeechError("Invalid Whisper language.")
        self.language = language
        self._ffmpeg = shutil.which("ffmpeg")
        self._whisper = shutil.which("whisper-cli")
        if not self._ffmpeg or not self._whisper:
            raise SpeechError("Install ffmpeg and whisper-cli to enable local speech.")
        self._lock = threading.Lock()

    @staticmethod
    def _run(argv: list[str], *, timeout: int, cwd: Path) -> None:
        try:
            subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=timeout, check=True)
        except (OSError, subprocess.SubprocessError):
            raise SpeechError("Local speech processing failed.") from None

    async def transcribe(self, audio: bytes) -> str:
        # A cancellation does not cancel the native decoder; the subprocess
        # deadlines still bound its lifetime and keep the worker lock held
        # until the subprocess has stopped.
        return await asyncio.to_thread(self.transcribe_sync, audio)

    def transcribe_sync(self, audio: bytes) -> str:
        if not isinstance(audio, bytes) or not 4 <= len(audio) <= MAX_AUDIO_BYTES:
            raise SpeechError("Voice note exceeds the size limit or is empty.")
        if not audio.startswith(b"OggS"):
            raise SpeechError("Expected an Ogg voice note.")
        if not self._lock.acquire(blocking=False):
            raise SpeechError("Local transcription is busy. Try again shortly.")
        try:
            with tempfile.TemporaryDirectory(prefix="donna-speech-") as directory:
                cwd = Path(directory)
                source = cwd / "note.ogg"
                pcm = cwd / "note.wav"
                result = cwd / "transcript"
                source.write_bytes(audio)
                # Cap decode to MAX_SECONDS+1, then check actual decoded
                # samples instead of relying on Telegram's claimed duration.
                self._run([
                    self._ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error",
                    "-protocol_whitelist", "file", "-f", "ogg", "-i", str(source),
                    "-map", "0:a:0", "-vn", "-sn", "-dn", "-t", str(MAX_SECONDS + 1),
                    "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(pcm),
                ], timeout=20, cwd=cwd)
                try:
                    with wave.open(str(pcm), "rb") as wav:
                        if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (16000, 1, 2):
                            raise SpeechError("Invalid decoded voice note.")
                        if not 0 < wav.getnframes() <= MAX_SECONDS * 16000:
                            raise SpeechError("Voice note exceeds the duration limit or is empty.")
                        samples = array("h", wav.readframes(wav.getnframes()))
                        if sys.byteorder != "little":
                            samples.byteswap()
                        # Exact/near-digital silence produces no task intents. More
                        # challenging background noise still requires human review.
                        if not samples or max(map(abs, samples)) <= 16:
                            return ""
                except (OSError, wave.Error, EOFError):
                    raise SpeechError("Invalid decoded voice note.") from None
                self._run([
                    self._whisper, "-m", str(self.model_path), "-f", str(pcm),
                    "-l", self.language, "-t", "2", "-ng", "-bo", "1", "-bs", "1",
                    "-nt", "-np", "-sns", "-otxt", "-of", str(result),
                ], timeout=180, cwd=cwd)
                try:
                    with result.with_suffix(".txt").open("rb") as out:
                        raw = out.read(MAX_TRANSCRIPT_BYTES + 1)
                    if len(raw) > MAX_TRANSCRIPT_BYTES:
                        raise SpeechError("Transcript exceeds the output limit.")
                    return raw.decode("utf-8").strip()
                except (OSError, UnicodeError):
                    raise SpeechError("Could not read local transcript.") from None
        finally:
            self._lock.release()
