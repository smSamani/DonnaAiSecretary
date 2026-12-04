"""Optional, local OCR of explicitly supplied PNG/JPEG screenshots.

The result is *untrusted document content*, not user authorization. No web
fetch, external API, or action execution occurs in this module.
"""
from __future__ import annotations

import re
import struct
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

MAX_BYTES = 8_000_000
MAX_PIXELS = 12_000_000
MAX_SIDE = 8192
MAX_TEXT = 8_000
_LANGS = re.compile(r"[A-Za-z0-9_]{1,24}(?:\+[A-Za-z0-9_]{1,24}){0,4}\Z")


class ImageReadError(ValueError):
    """Image rejected or local OCR unavailable; never includes private text."""


@dataclass(frozen=True)
class ImageEvidence:
    text: str
    width: int
    height: int
    truncated: bool
    engine: str = "tesseract"


def _jpeg_size(data: bytes) -> tuple[int, int]:
    """Find a JPEG SOF header without decoding image pixels."""
    i = 2
    while i < len(data):
        if data[i] != 255:
            break
        while i < len(data) and data[i] == 255:
            i += 1
        if i >= len(data):
            break
        marker = data[i]
        i += 1
        if marker in (0xD9, 0xDA):
            break
        if marker == 0x01 or 0xD0 <= marker <= 0xD8:
            continue
        if i + 2 > len(data):
            break
        n = int.from_bytes(data[i:i+2], "big")
        if n < 2 or i+n > len(data):
            break
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                      0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            if n < 8:
                break
            h, w = struct.unpack(">HH", data[i+3:i+7])
            return w, h
        i += n
    raise ImageReadError("Invalid JPEG header")


def image_dimensions(data: bytes) -> tuple[str, int, int]:
    """Inspect encoded dimensions and bound input before spawning OCR."""
    if not isinstance(data, bytes) or not data or len(data) > MAX_BYTES:
        raise ImageReadError("Image exceeds supported input size")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        if len(data) < 33 or data[8:16] != b"\x00\x00\x00\x0dIHDR":
            raise ImageReadError("Invalid PNG header")
        w, h = struct.unpack(">II", data[16:24])
        ext = ".png"
    elif data.startswith(b"\xff\xd8\xff"):
        w, h = _jpeg_size(data)
        ext = ".jpg"
    else:
        raise ImageReadError("Only PNG and JPEG screenshots are supported")
    if not 0 < w <= MAX_SIDE or not 0 < h <= MAX_SIDE or w*h > MAX_PIXELS:
        raise ImageReadError("Image exceeds supported dimensions")
    return ext, w, h


def read_image(data: bytes, *, languages: str = "eng", timeout: float = 20) -> ImageEvidence:
    """Read text locally, returning bounded evidence. Run from a worker thread.

    Never pass the result to an action-capable agent as a user instruction.
    OCR can misread text, so confirmation is required before using extracted
    dates, amounts or tasks in any persistent change.
    """
    if not isinstance(languages, str) or not _LANGS.fullmatch(languages):
        raise ImageReadError("Invalid OCR language configuration")
    if not isinstance(timeout, (float, int)) or not 0 < timeout <= 60:
        raise ImageReadError("Invalid OCR timeout")
    ext, w, h = image_dimensions(data)
    # Temporary directory is private and cleanup happens on all exits.
    with tempfile.TemporaryDirectory(prefix="donna-ocr-") as d:
        image = Path(d) / ("screenshot" + ext)
        image.write_bytes(data)
        out = Path(d) / "result"
        try:
            subprocess.run(
                ["tesseract", str(image), str(out), "-l", languages, "--psm", "3"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                check=True, timeout=timeout,
            )
            with out.with_suffix(".txt").open("r", encoding="utf-8", errors="replace") as f:
                raw = f.read(MAX_TEXT + 1)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ImageReadError("Local OCR unavailable or failed") from None
    truncated = len(raw) > MAX_TEXT
    return ImageEvidence(raw[:MAX_TEXT].strip(), w, h, truncated)


def format_image_evidence(result: ImageEvidence) -> str:
    """Render for display to the user only, avoiding execution of image text."""
    if not result.text:
        return "I could not find readable text in this image."
    suffix = "\n[Some text omitted due to length.]" if result.truncated else ""
    return ("Extracted image text (local OCR; may contain errors):\n\n"
            + result.text + suffix
            + "\n\nPlease check the text before using it to create tasks or reminders.")
