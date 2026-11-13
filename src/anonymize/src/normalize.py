from __future__ import annotations

import unicodedata


def normalize_text(text: str) -> str:
    """NFC and whitespace normalization without stripping Vietnamese diacritics."""
    text = unicodedata.normalize("NFC", text)
    lines = [" ".join(line.split()) for line in text.splitlines()]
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
