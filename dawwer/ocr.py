"""Offline text recognition with the OCR engine built into Windows 10 and 11."""

from __future__ import annotations

import atexit
import asyncio
import re
import sys
import threading

from PIL import Image

_engines = None
_lock = threading.Lock()


def release_engines():
    """Drop WinRT references before Qt tears down the Windows apartment."""
    global _engines
    with _lock:
        _engines = None


atexit.register(release_engines)


def _load():
    global _engines
    if _engines is not None:
        return _engines
    _engines = []
    if sys.platform != "win32":
        return _engines
    try:
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine
    except ImportError:
        return _engines
    tags = [lang.language_tag for lang in OcrEngine.available_recognizer_languages]
    # English first because it is several times faster; Arabic runs when the page isn't clearly English.
    ordered = sorted(tags, key=lambda t: (not t.lower().startswith("en"), not t.lower().startswith("ar")))
    used = set()
    for tag in ordered:
        primary = tag.split("-")[0].lower()
        if primary in used or len(_engines) == 2:
            continue
        engine = OcrEngine.try_create_from_language(Language(tag))
        if engine is not None:
            used.add(primary)
            _engines.append((tag, engine))
    return _engines


def available() -> list[str]:
    with _lock:
        return [tag for tag, _ in _load()]


def _bitmap(image: Image.Image):
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.storage.streams import DataWriter

    image = image.convert("RGBA")
    writer = DataWriter()
    writer.write_bytes(image.tobytes("raw", "BGRA"))
    return SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8,
                                                   image.width, image.height)


def recognize(image: Image.Image) -> str:
    """Text in the image, read with each available language. Empty when OCR is unavailable."""
    with _lock:
        engines = _load()
        if not engines:
            return ""
        from winrt.windows.media.ocr import OcrEngine

        limit = min(OcrEngine.max_image_dimension, 4000)
        if max(image.size) > limit:
            image = image.copy()
            image.thumbnail((limit, limit))
        if min(image.size) < 40:
            return ""
        bitmap = _bitmap(image)

        async def run():
            texts = []
            for i, (_, engine) in enumerate(engines):
                result = await engine.recognize_async(bitmap)
                text = result.text.strip()
                if text:
                    texts.append(text)
                if i == 0 and len(engines) > 1 and looks_english(text):
                    break
            return texts

        return "\n".join(dict.fromkeys(asyncio.run(run())))


def looks_english(text: str) -> bool:
    """True when the English reading is real words, so the slower Arabic pass can be skipped."""
    words = text.split()
    if len(words) < 12:
        return False
    clean = [w for w in words if re.fullmatch(r"[A-Za-z][A-Za-z'’.,:;()-]*", w)]
    vowels = [w for w in clean if re.search(r"[aeiouyAEIOUY]", w)]
    return len(clean) / len(words) > 0.7 and len(vowels) / len(words) > 0.6
