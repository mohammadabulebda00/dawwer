"""Read the text inside documents, spreadsheets, slides, PDFs, emails, ebooks and images."""

from __future__ import annotations

import datetime
import email
import html
import io
import os
import posixpath
import re
import zipfile
from email import policy
from typing import Callable, Iterator
from xml.etree import ElementTree

from . import ocr

KINDS = {
    "pdf": {".pdf"},
    "word": {".docx", ".docm", ".odt"},
    "excel": {".xlsx", ".xlsm", ".xls", ".xlsb", ".ods", ".csv", ".tsv"},
    "slides": {".pptx", ".pptm", ".odp"},
    "text": {".txt", ".md", ".rtf", ".json", ".xml", ".html", ".htm", ".log", ".ini", ".cfg", ".yaml",
             ".yml", ".py", ".js", ".ts", ".css", ".sql", ".bat", ".ps1", ".sh", ".java", ".c", ".cpp",
             ".h", ".cs", ".php", ".srt", ".vtt", ".tex", ".eml", ".epub"},
    "image": {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".gif"},
}
KIND_OF = {ext: kind for kind, exts in KINDS.items() for ext in exts}

MAX_TEXT_FILE = 20 * 1024 * 1024
MAX_DOC_FILE = 200 * 1024 * 1024
MAX_IMAGE_FILE = 40 * 1024 * 1024
MAX_CHARS = 3_000_000
OCR_PAGES = 200  # scanned pages read per PDF


class Skip(Exception):
    """The file is readable but has nothing useful to index."""


class Stopped(Exception):
    """The caller asked to stop in the middle of a long file."""


def kind_of(path: str) -> str | None:
    return KIND_OF.get(os.path.splitext(path)[1].lower())


def _decode(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", "replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    try:
        return data.decode("cp1256")  # Arabic Windows
    except UnicodeDecodeError:
        return data.decode("latin-1")


def _plain(path: str, ext: str) -> Iterator[tuple[str, str]]:
    if os.path.getsize(path) > MAX_TEXT_FILE:
        raise Skip("too large")
    with open(path, "rb") as f:
        data = f.read()
    if b"\x00" in data[:4096] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise Skip("binary")
    text = _decode(data)
    if ext in (".html", ".htm", ".xml"):
        text = _strip_tags(text)
    elif ext == ".rtf":
        text = re.sub(r"\\u(-?\d+)\??", lambda m: chr(int(m.group(1)) % 65536), text)
        text = re.sub(r"\\'([0-9a-f]{2})", lambda m: bytes.fromhex(m.group(1)).decode("cp1256", "replace"), text)
        text = re.sub(r"\\[a-z]+-?\d* ?|[{}]", " ", text)
    yield "", text


def _strip_tags(markup: str) -> str:
    markup = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", markup)
    return html.unescape(re.sub(r"<[^>]+>", " ", markup))


def _eml(path: str) -> Iterator[tuple[str, str]]:
    if os.path.getsize(path) > MAX_DOC_FILE:
        raise Skip("too large")
    with open(path, "rb") as f:
        message = email.message_from_binary_file(f, policy=policy.default)
    lines = [f"{key}: {message[key]}" for key in ("Subject", "From", "To", "Date") if message[key]]
    lines += [part.get_filename() for part in message.iter_attachments() if part.get_filename()]
    body = message.get_body(preferencelist=("plain", "html"))
    if body is not None:
        content = body.get_content()
        lines.append(_strip_tags(content) if body.get_content_subtype() == "html" else content)
    yield "", "\n".join(lines)


def _epub(path: str) -> Iterator[tuple[str, str]]:
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        chapters = [n for n in names if n.lower().endswith((".xhtml", ".html", ".htm"))]
        # The package file lists the chapters in reading order.
        package = next((n for n in names if n.endswith(".opf")), None)
        if package:
            root = ElementTree.fromstring(z.read(package))
            items = {el.get("id"): el.get("href") for el in root.iter() if el.tag.endswith("}item")}
            spine = [items.get(el.get("idref")) for el in root.iter() if el.tag.endswith("}itemref")]
            ordered = [posixpath.normpath(posixpath.join(posixpath.dirname(package), h)) for h in spine if h]
            chapters = [n for n in ordered if n in names] or chapters
        for i, name in enumerate(chapters, 1):
            yield f"chapter {i}", _strip_tags(_decode(z.read(name)))


def _xml_text(data: bytes, para_tags: tuple[str, ...], text_tags: tuple[str, ...]) -> str:
    out = []
    for event, element in ElementTree.iterparse(io.BytesIO(data), events=("end",)):
        tag = element.tag.rsplit("}", 1)[-1]
        if tag in text_tags and element.text:
            out.append(element.text)
        elif tag == "tab":
            out.append("\t")
        elif tag in para_tags:
            out.append("\n")
    return "".join(out)


def _docx(path: str) -> Iterator[tuple[str, str]]:
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        parts = ["word/document.xml"] + sorted(n for n in names if re.match(r"word/(header|footer|footnotes|endnotes)\d*\.xml$", n))
        text = "".join(_xml_text(z.read(n), ("p", "br"), ("t",)) for n in parts if n in names)
    yield "", text


def _pptx(path: str) -> Iterator[tuple[str, str]]:
    with zipfile.ZipFile(path) as z:
        slides = [n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)]
        slides.sort(key=lambda n: int(re.findall(r"\d+", n)[-1]))
        names = set(z.namelist())
        for i, name in enumerate(slides, 1):
            text = _xml_text(z.read(name), ("p",), ("t",))
            notes = _notes_of(z, name, names)
            yield f"slide {i}", f"{text}\n{notes}" if notes else text


def _notes_of(z: zipfile.ZipFile, slide: str, names: set) -> str:
    """The speaker notes that belong to a slide."""
    rels = f"ppt/slides/_rels/{posixpath.basename(slide)}.rels"
    if rels not in names:
        return ""
    for element in ElementTree.fromstring(z.read(rels)):
        target = element.get("Target", "")
        if element.get("Type", "").endswith("/notesSlide"):
            path = posixpath.normpath(posixpath.join("ppt/slides", target))
            if path in names:
                text = _xml_text(z.read(path), ("p",), ("t",)).strip()
                return "" if text.isdigit() else text  # an empty notes page only holds its number
    return ""


def _opendocument(path: str) -> Iterator[tuple[str, str]]:
    with zipfile.ZipFile(path) as z:
        root = ElementTree.fromstring(z.read("content.xml"))
    lines = ["".join(el.itertext()) for el in root.iter() if el.tag.rsplit("}", 1)[-1] in ("p", "h")]
    yield "", "\n".join(lines)


def _cell(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))  # 1042, not 1042.0
    if isinstance(value, datetime.datetime) and value.time() == datetime.time():
        return str(value.date())
    return str(value).strip()


def _excel(path: str) -> Iterator[tuple[str, str]]:
    """xlsx, xlsm, xls and xlsb, through the calamine reader (many times faster than openpyxl)."""
    from python_calamine import CalamineWorkbook

    with open(path, "rb") as f:
        book = CalamineWorkbook.from_filelike(f)
        for name in book.sheet_names:
            lines, chars = [], 0
            for row in book.get_sheet_by_name(name).to_python(skip_empty_area=True):
                cells = [text for text in (_cell(v) for v in row if v is not None) if text]
                if cells:
                    line = "  ".join(cells)
                    lines.append(line)
                    chars += len(line)
                    if chars > MAX_CHARS // 4:
                        break
            if lines:
                yield f"sheet {name}", "\n".join(lines)


def _pdf(path: str, use_ocr: bool, flags: dict, stop: Callable[[], bool] | None) -> Iterator[tuple[str, str]]:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(path)
    try:
        scanned = 0
        for i in range(len(doc)):
            page = doc[i]
            try:
                text = page.get_textpage().get_text_range()
                if len(text.strip()) < 20:
                    flags["needs_ocr"] = True
                if len(text.strip()) < 20 and use_ocr and scanned < OCR_PAGES:
                    if stop and stop():
                        raise Stopped
                    scanned += 1
                    image = page.render(scale=2).to_pil()
                    text = (text + "\n" + ocr.recognize(image)).strip()
                if text.strip():
                    yield f"page {i + 1}", text
            finally:
                page.close()
    finally:
        doc.close()


def _image(path: str) -> Iterator[tuple[str, str]]:
    from PIL import Image

    if os.path.getsize(path) > MAX_IMAGE_FILE:
        raise Skip("too large")
    with Image.open(path) as image:
        if min(image.size) < 120:
            raise Skip("too small")
        image.seek(0)
        frame = image.convert("RGB")
    text = ocr.recognize(frame)
    if len(text.strip()) < 3:
        raise Skip("no text")
    yield "", text


def extract(path: str, use_ocr: bool = True, flags: dict | None = None,
            stop: Callable[[], bool] | None = None) -> list[tuple[str, str]]:
    """Return [(place, text)] for a file. place is '' or e.g. 'page 3', 'sheet Sales', 'slide 2'.

    flags["needs_ocr"] is set when OCR was off and would have found more text.
    """
    flags = {} if flags is None else flags
    ext = os.path.splitext(path)[1].lower()
    kind = KIND_OF.get(ext)
    if kind is None:
        raise Skip("unsupported")
    if kind != "text" and os.path.getsize(path) > MAX_DOC_FILE:
        raise Skip("too large")
    if ext == ".eml":
        parts = _eml(path)
    elif ext == ".epub":
        parts = _epub(path)
    elif ext in (".csv", ".tsv") or kind == "text":
        parts = _plain(path, ext)
    elif ext in (".docx", ".docm"):
        parts = _docx(path)
    elif ext in (".pptx", ".pptm"):
        parts = _pptx(path)
    elif ext in (".odt", ".ods", ".odp"):
        parts = _opendocument(path)
    elif kind == "excel":
        parts = _excel(path)
    elif kind == "pdf":
        parts = _pdf(path, use_ocr, flags, stop)
    elif kind == "image":
        if not use_ocr or not ocr.available():
            flags["needs_ocr"] = True
            raise Skip("ocr off")
        parts = _image(path)
    else:
        raise Skip("unsupported")

    out, total = [], 0
    for place, text in parts:
        text = text.strip()
        if not text:
            continue
        out.append((place, text[: MAX_CHARS - total]))
        total += len(text)
        if total >= MAX_CHARS:
            break
    if not out:
        raise Skip("no text")
    return out
