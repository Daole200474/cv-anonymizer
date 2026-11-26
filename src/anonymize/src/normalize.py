from __future__ import annotations

import re
import unicodedata

_LETTER_SPACED_LINE = re.compile(
    r"^(?:[A-ZÀ-ỸĐ](?:[ \t]+[A-ZÀ-ỸĐ]){3,})$"
)


def _collapse_letter_spaced_line(line: str) -> str:
    """Collapse decorative letter-spaced uppercase headers such as 'V U V I E T H O A N G' or 'A B O U T M E'."""
    raw = line.strip()
    if len(raw) < 7 or any(ch.islower() or ch.isdigit() for ch in raw):
        return " ".join(line.split())
    # Must consist predominantly of 1-2 uppercase letter tokens separated by spaces
    tokens = raw.split()
    if len(tokens) < 4 or not all(1 <= len(t) <= 2 and t.isalpha() and t.isupper() for t in tokens):
        return " ".join(line.split())
    # If original line used multi-space word breaks (e.g. "A B O U T   M E"), preserve word boundaries
    groups = re.split(r"[ \t]{2,}", raw)
    if len(groups) >= 2:
        return " ".join("".join(g.split()) for g in groups if g.strip())
    if _LETTER_SPACED_LINE.fullmatch(raw):
        return "".join(tokens)
    return " ".join(tokens)


def normalize_text(text: str) -> str:
    """NFC and whitespace normalization without stripping Vietnamese diacritics."""
    text = unicodedata.normalize("NFC", text)
    lines = [_collapse_letter_spaced_line(line) for line in text.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def language_hints(text: str) -> tuple[list[str], bool]:
    lower = text.lower()
    vi_markers = (" và ", " kỹ năng", "kinh nghiệm", "địa chỉ", "ngày sinh", "họ tên")
    en_markers = (" the ", " skills", "experience", "address", "date of birth", "full name")
    has_diacritic = any("\u00c0" <= char <= "\u1ef9" for char in text)
    vi = has_diacritic or any(marker in lower for marker in vi_markers)
    en = any(marker in lower for marker in en_markers)
    languages = (["vi"] if vi else []) + (["en"] if en else [])
    return languages, not bool(languages) or len(languages) == 2
