"""Normalize Arabic and Latin text so searches match the way people type."""

from __future__ import annotations

import re

# Characters dropped entirely: Arabic diacritics, Quranic marks, tatweel, bidi controls.
_DROP = set(chr(c) for c in range(0x064B, 0x0660)) | {"\u0670", "\u0640", "\u200c", "\u200d",
                                                       "\u200e", "\u200f", "\u202a", "\u202b",
                                                       "\u202c", "\u202d", "\u202e", "\u061c"}
_MAP = {
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
    "ى": "ي", "ئ": "ي", "ؤ": "و", "ة": "ه",
    "ک": "ك", "ی": "ي", "ڤ": "ف", "گ": "ك",
}
for i in range(10):
    _MAP[chr(0x0660 + i)] = str(i)  # Arabic-Indic digits
    _MAP[chr(0x06F0 + i)] = str(i)  # Persian digits

ARABIC = re.compile(r"[\u0600-\u06ff]")
WORD = re.compile(r"\w+", re.UNICODE)
# Attached prefixes worth peeling off so «دفاتر» also finds «الدفاتر» and «بالدفاتر».
_PREFIXES = ("وبال", "وكال", "وال", "بال", "كال", "فال", "لل", "ال")


def normalize_char(char: str) -> str:
    if char in _DROP:
        return ""
    return _MAP.get(char, char).lower()


def normalize(text: str) -> str:
    return "".join(normalize_char(c) for c in text)


def normalize_with_map(text: str) -> tuple[str, list[int]]:
    """Normalize and return, for each output character, its index in the original."""
    out, where = [], []
    for i, char in enumerate(text):
        for piece in normalize_char(char):
            out.append(piece)
            where.append(i)
    return "".join(out), where


def stem(word: str) -> str:
    for prefix in _PREFIXES:
        if word.startswith(prefix) and len(word) - len(prefix) >= 2:
            return word[len(prefix):]
    return word


def index_text(text: str) -> str:
    """Text stored in the search index: normalized, plus a bare form of words with prefixes."""
    norm = normalize(text)
    extra = []
    for word in WORD.findall(norm):
        if ARABIC.match(word):
            bare = stem(word)
            if bare != word:
                extra.append(bare)
    return norm + ("\n" + " ".join(extra) if extra else "")


def query_terms(query: str) -> list[str]:
    return [w for w in WORD.findall(normalize(query)) if w]


# "exact phrase", -excluded, or a plain word.
_TOKEN = re.compile(r'(-?)["“”«]([^"“”«»]*)["“”»]|(-?)([^\s"“”«»]+)')


def parse_query(query: str) -> tuple[list[tuple[str, bool]], list[str]]:
    """Split what a person typed into ([(term, is_phrase)], [excluded terms]), all normalized."""
    wanted, excluded = [], []
    for match in _TOKEN.finditer(query):
        quoted = match.group(2) is not None
        minus = match.group(1) if quoted else match.group(3)
        words = query_terms(match.group(2) if quoted else match.group(4))
        if not words:
            continue
        if minus:
            excluded.append(" ".join(words))
        elif quoted:
            wanted.append((" ".join(words), True))
        else:
            wanted += [(word, False) for word in words]
    return wanted, excluded


def forms(term: str) -> list[str]:
    """A word as typed, plus its bare form: «الدفاتر» also finds «دفاتر»."""
    if ARABIC.match(term):
        bare = stem(term)
        # Three letters at least, so «الله» doesn't turn into every word starting «له».
        if bare != term and len(bare) >= 3:
            return [term, bare]
    return [term]


def fts_query(query: str) -> str:
    """Turn what a person typed into an FTS5 query: every word must appear, as a prefix.

    "quoted words" must appear together and in order. -words are handled by excluded_query.
    """
    wanted, _ = parse_query(query)
    parts = []
    for term, phrase in wanted:
        if phrase:
            parts.append(f'"{term}"')
        else:
            options = [f'"{form}"*' for form in forms(term)]
            parts.append(options[0] if len(options) == 1 else "(" + " OR ".join(options) + ")")
    return " AND ".join(parts)


def excluded_query(query: str) -> str:
    """FTS5 query for what the person typed with a minus: files that match it are left out."""
    return " OR ".join(f'"{term}"' for term in parse_query(query)[1])


def snippet(text: str, query: str, width: int = 220) -> list[tuple[str, bool]]:
    """Return [(text, highlighted)] around the first match, using the original characters."""
    wanted, _ = parse_query(query)
    terms = sorted({form for term, phrase in wanted for form in ([term] if phrase else forms(term))},
                   key=len, reverse=True)
    norm, where = normalize_with_map(text)
    spans = []
    for term in terms:
        start = 0
        while True:
            pos = norm.find(term, start)
            if pos < 0:
                break
            end = where[pos + len(term) - 1] + 1
            while end < len(text) and not normalize_char(text[end]):  # keep marks with their letter
                end += 1
            spans.append((where[pos], end))
            start = pos + len(term)
    spans.sort()
    merged = []
    for a, b in spans:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))

    center = merged[0][0] if merged else 0
    lo = max(0, center - width // 3)
    hi = min(len(text), lo + width)
    lo = max(0, hi - width) if hi == len(text) else lo
    # Start and end on word boundaries.
    if lo > 0:
        space = text.rfind(" ", max(0, lo - 20), lo)
        lo = space + 1 if space >= 0 else lo
    if hi < len(text):
        space = text.find(" ", hi, hi + 20)
        hi = space if space >= 0 else hi

    pieces, cursor = [], lo
    for a, b in merged:
        if b <= lo or a >= hi:
            continue
        a, b = max(a, lo), min(b, hi)
        if a > cursor:
            pieces.append((text[cursor:a], False))
        pieces.append((text[a:b], True))
        cursor = b
    if cursor < hi:
        pieces.append((text[cursor:hi], False))
    pieces = [(re.sub(r"\s+", " ", p), h) for p, h in pieces]
    if lo > 0:
        pieces.insert(0, ("…", False))
    if hi < len(text):
        pieces.append(("…", False))
    return pieces
