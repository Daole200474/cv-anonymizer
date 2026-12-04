"""Source-bounded IELTS evidence; overall and component scores stay separate."""
from __future__ import annotations

import re


_NOT_RESULT = re.compile(r"\b(?:prep(?:aration)?|practice|mock|course|not|never|without|no)\b|không|chưa|luyện\s+thi|ôn\s+luyện|thi\s+thử|mục\s+tiêu|dự\s+kiến", re.IGNORECASE)
_INLINE_BAND = re.compile(
    r"\bielts\b(?:\s+(?:academic|general(?:\s+training)?|ukvi|overall))*"
    r"[\s(:=–-]*(?:(?:overall|band|score)\s*[:=]?\s*)?"
    r"(?P<band>\d+(?:[.,]\d+)?)(?!\w|\.\d)", re.IGNORECASE,
)
_COMPONENTS = {"listening": "listening", "reading": "reading", "writing": "writing", "speaking": "speaking"}


def _band(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(str(value).replace(",", "."))
    except (ValueError, TypeError):
        return None
    return number if 0 <= number <= 9 and (number * 2).is_integer() else None


def ielts_language_evidence(certificate: dict) -> dict | None:
    """A valid full IELTS result supports unquantified four-skill requirements.

    This is a scoring policy about available evidence, not a claim that every
    component attained the overall band. No CEFR or validity period is invented.
    """
    name = str(certificate.get("name") or "")
    if not re.search(r"\bielts\b", name, re.IGNORECASE) or _NOT_RESULT.search(name):
        return None
    if re.search(r"life\s+skills?", name, re.IGNORECASE):
        return {"test_type": "ielts life skills", "score": None, "cefr": None, "language_skills": []}
    components = [skill for label, skill in _COMPONENTS.items() if re.search(rf"\b{label}\b", name, re.IGNORECASE)]
    score = _band(certificate.get("score"))
    if certificate.get("score") is None:
        score_name = re.sub(r"\b(?:listening|reading|writing|speaking)\b", "", name, flags=re.IGNORECASE) if len(components) == 1 else name
        match = _INLINE_BAND.search(score_name)
        score = _band(match["band"]) if match else None
    if components:
        # A standalone Reading/Speaking result cannot establish an overall band.
        return {"test_type": "ielts " + " ".join(components), "score": score,
                "cefr": None, "language_skills": components if score is not None and score > 0 else []}
    return {"test_type": "ielts", "score": score, "cefr": None,
            "language_skills": sorted(_COMPONENTS) if score is not None and score > 0 else []}
