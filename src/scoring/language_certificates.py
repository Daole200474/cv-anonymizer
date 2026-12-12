"""Source-bounded language certificate evidence; never invents scores or CEFR."""
from __future__ import annotations

import re


_NOT_RESULT = re.compile(
    r"\b(?:prep(?:aration)?|practice|mock|course|not|never|without|no)\b"
    r"|không|chưa|luyện\s+thi|ôn\s+luyện|thi\s+thử|mục\s+tiêu|dự\s+kiến",
    re.IGNORECASE,
)
_INLINE_BAND = re.compile(
    r"\bielts\b(?:\s+(?:academic|general(?:\s+training)?|ukvi|overall))*"
    r"[\s(:=–-]*(?:(?:overall|band|score)\s*[:=]?\s*)?"
    r"(?P<band>\d+(?:[.,]\d+)?)(?!\w|\.\d)",
    re.IGNORECASE,
)
_INLINE_TOEIC = re.compile(
    r"\btoeic\b(?:\s+(?:l\s*&\s*r|lr|listening(?:\s*(?:and|&|/)\s*reading)?|"
    r"s\s*&\s*w|sw|speaking(?:\s*(?:and|&|/)\s*writing)?|"
    r"4\s*(?:skills?|kỹ\s*năng)|four\s+skills?|overall|test|certificate))*"
    r"[\s(:=–-]*(?:(?:overall|total|score|điểm)\s*[:=]?\s*)?"
    r"(?P<score>\d{2,4})(?:\s*(?:pts?|points?|điểm))?(?!\w|\.\d)",
    re.IGNORECASE,
)
_INLINE_TOEFL = re.compile(
    r"\btoefl\b(?:\s+(?P<variant>ibt|itp|pbt|cbt|essentials))?"
    r"[\s(:=–-]*(?:(?:overall|total|score|điểm)\s*[:=]?\s*)?"
    r"(?P<score>\d{2,3})(?:\s*(?:pts?|points?|điểm))?(?!\w|\.\d)",
    re.IGNORECASE,
)
_INLINE_PTE = re.compile(
    r"\bpte\b(?:\s+(?:academic|general|core))?"
    r"[\s(:=–-]*(?:(?:overall|score|điểm)\s*[:=]?\s*)?"
    r"(?P<score>\d{2})(?:\s*(?:pts?|points?|điểm))?(?!\w|\.\d)",
    re.IGNORECASE,
)
_INLINE_VSTEP = re.compile(
    r"\bvstep\b(?:\s+(?:3\s*[-–]\s*5|english))?"
    r"[\s(:=–-]*(?:(?:level|bậc|grade|score|điểm)\s*[:=]?\s*)?"
    r"(?:(?P<cefr>b1|b2|c1)\b|(?P<score>\d+(?:[.,]\d+)?)(?!\w|\.\d))",
    re.IGNORECASE,
)
_INLINE_CEFR = re.compile(r"\b(a1|a2|b1|b2|c1|c2)\b", re.IGNORECASE)
_COMPONENTS = {
    "listening": "listening",
    "reading": "reading",
    "writing": "writing",
    "speaking": "speaking",
}
_FOUR_SKILLS = sorted(_COMPONENTS)
_CAMBRIDGE_LEVELS = (
    (re.compile(r"\b(?:cambridge\s+)?(?:c2\s+proficiency|cpe)\b", re.IGNORECASE), "c2"),
    (re.compile(r"\b(?:cambridge\s+)?(?:c1\s+advanced|cae)\b", re.IGNORECASE), "c1"),
    (re.compile(r"\b(?:cambridge\s+)?(?:b2\s+first|fce)\b", re.IGNORECASE), "b2"),
    (re.compile(r"\b(?:cambridge\s+)?(?:b1\s+preliminary|cambridge\s+pet)\b", re.IGNORECASE), "b1"),
    (re.compile(r"\b(?:cambridge\s+)?(?:a2\s+key|cambridge\s+ket)\b", re.IGNORECASE), "a2"),
)


def _number(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(str(value).replace(",", "."))
    except (ValueError, TypeError):
        return None


def _band(value: object) -> float | None:
    number = _number(value)
    if number is None:
        return None
    return number if 0 <= number <= 9 and (number * 2).is_integer() else None


def _toeic_score(value: object, *, max_score: int = 990, min_score: int = 10) -> int | None:
    number = _number(value)
    if number is None or not number.is_integer():
        return None
    score = int(number)
    return score if min_score <= score <= max_score else None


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
    components = [
        skill for label, skill in _COMPONENTS.items()
        if re.search(rf"\b{label}\b", name, re.IGNORECASE)
    ]
    score = _band(certificate.get("score"))
    if certificate.get("score") is None:
        score_name = (
            re.sub(r"\b(?:listening|reading|writing|speaking)\b", "", name, flags=re.IGNORECASE)
            if len(components) == 1
            else name
        )
        match = _INLINE_BAND.search(score_name)
        score = _band(match["band"]) if match else None
    if components:
        # A standalone Reading/Speaking result cannot establish an overall band.
        return {
            "test_type": "ielts " + " ".join(components),
            "score": score,
            "cefr": None,
            "language_skills": components if score is not None and score > 0 else [],
        }
    return {
        "test_type": "ielts",
        "score": score,
        "cefr": None,
        "language_skills": _FOUR_SKILLS if score is not None and score > 0 else [],
    }


def toeic_language_evidence(certificate: dict) -> dict | None:
    """A valid standard TOEIC result supports Listening and Reading only.

    Standard TOEIC (10-990) does not test Speaking or Writing, so it never
    implies communication/speaking/writing unless the certificate explicitly
    states 4 skills or Speaking & Writing. Years (e.g. 2020) are rejected.
    """
    name = str(certificate.get("name") or "")
    if not re.search(r"\btoeic\b", name, re.IGNORECASE) or _NOT_RESULT.search(name):
        return None
    four_skills = bool(re.search(r"\b(?:4\s*skills?|four\s+skills?)\b|4\s*kỹ\s*năng", name, re.IGNORECASE))
    sw_only = bool(
        re.search(r"\b(?:s\s*&\s*w|sw|speaking\s*(?:and|&|/)\s*writing)\b", name, re.IGNORECASE)
        and not four_skills
        and not re.search(r"\b(?:listening|reading|l\s*&\s*r)\b", name, re.IGNORECASE)
    )
    explicit_components = [
        skill for label, skill in _COMPONENTS.items()
        if re.search(rf"\b{label}\b", name, re.IGNORECASE)
    ]
    max_score = 400 if sw_only else 990
    score = _toeic_score(certificate.get("score"), max_score=max_score)
    if certificate.get("score") is None:
        match = _INLINE_TOEIC.search(name)
        if match:
            score = _toeic_score(match["score"], max_score=max_score)

    has_valid_score = score is not None and score > 0
    if four_skills:
        return {
            "test_type": "toeic",
            "score": score,
            "cefr": None,
            "language_skills": _FOUR_SKILLS if has_valid_score else [],
        }
    if sw_only:
        return {
            "test_type": "toeic speaking writing",
            "score": score,
            "cefr": None,
            "language_skills": ["speaking", "writing"] if has_valid_score else [],
        }
    if explicit_components and set(explicit_components) != {"listening", "reading"}:
        return {
            "test_type": "toeic " + " ".join(explicit_components),
            "score": score,
            "cefr": None,
            "language_skills": explicit_components if has_valid_score else [],
        }
    return {
        "test_type": "toeic",
        "score": score,
        "cefr": None,
        "language_skills": ["listening", "reading"] if has_valid_score else [],
    }


def _toefl_evidence(certificate: dict) -> dict | None:
    name = str(certificate.get("name") or "")
    if not re.search(r"\btoefl\b", name, re.IGNORECASE) or _NOT_RESULT.search(name):
        return None
    variant_match = re.search(r"\b(ibt|itp|pbt|cbt)\b", name, re.IGNORECASE)
    variant = variant_match.group(1).lower() if variant_match else None
    raw_score = _number(certificate.get("score"))
    if raw_score is None:
        match = _INLINE_TOEFL.search(name)
        if match:
            raw_score = _number(match["score"])
            variant = variant or (match["variant"].lower() if match["variant"] else None)
    score: int | None = None
    if raw_score is not None and raw_score.is_integer():
        val = int(raw_score)
        if variant == "ibt" and 1 <= val <= 120:
            score = val
        elif variant in {"itp", "pbt"} and 310 <= val <= 677:
            score = val
        elif variant is None:
            if 1 <= val <= 120:
                score, variant = val, "ibt"
            elif 310 <= val <= 677:
                score, variant = val, "itp"
    if variant == "ibt":
        skills = _FOUR_SKILLS if score is not None else []
        test_type = "toefl ibt"
    elif variant in {"itp", "pbt"}:
        skills = ["listening", "reading"] if score is not None else []
        test_type = f"toefl {variant}"
    else:
        skills = []
        test_type = "toefl"
    return {
        "language": "English",
        "test_type": test_type,
        "score": score,
        "cefr": None,
        "proficiency": None,
        "language_skills": skills,
    }


def _vstep_aptis_pte_cambridge(certificate: dict) -> dict | None:
    name = str(certificate.get("name") or "")
    if _NOT_RESULT.search(name):
        return None
    if re.search(r"\bvstep\b", name, re.IGNORECASE):
        cefr = None
        score = _number(certificate.get("score"))
        match = _INLINE_VSTEP.search(name)
        if match:
            if match["cefr"]:
                cefr = match["cefr"].lower()
            elif score is None and match["score"]:
                score = _number(match["score"])
        if cefr is None:
            cefr_match = _INLINE_CEFR.search(name)
            if cefr_match and cefr_match.group(1).lower() in {"b1", "b2", "c1"}:
                cefr = cefr_match.group(1).lower()
        valid_score = score if score is not None and 4.0 <= score <= 10.0 else None
        return {
            "language": "English",
            "test_type": "vstep",
            "score": valid_score,
            "cefr": cefr,
            "proficiency": None,
            "language_skills": _FOUR_SKILLS if (cefr or valid_score is not None) else [],
        }
    if re.search(r"\baptis\b", name, re.IGNORECASE):
        cefr_match = _INLINE_CEFR.search(name)
        cefr = cefr_match.group(1).lower() if cefr_match else None
        return {
            "language": "English",
            "test_type": "aptis",
            "score": None,
            "cefr": cefr,
            "proficiency": None,
            "language_skills": _FOUR_SKILLS if cefr else [],
        }
    if re.search(r"\bpte\b", name, re.IGNORECASE):
        raw = _number(certificate.get("score"))
        if raw is None:
            match = _INLINE_PTE.search(name)
            raw = _number(match["score"]) if match else None
        score = int(raw) if raw is not None and raw.is_integer() and 10 <= int(raw) <= 90 else None
        return {
            "language": "English",
            "test_type": "pte",
            "score": score,
            "cefr": None,
            "proficiency": None,
            "language_skills": _FOUR_SKILLS if score is not None else [],
        }
    for pattern, cefr in _CAMBRIDGE_LEVELS:
        if pattern.search(name):
            return {
                "language": "English",
                "test_type": "cambridge",
                "score": None,
                "cefr": cefr,
                "proficiency": None,
                "language_skills": _FOUR_SKILLS,
            }
    return None


def _non_english_certificate(certificate: dict) -> dict | None:
    name = str(certificate.get("name") or "")
    if _NOT_RESULT.search(name):
        return None
    if re.search(r"\bjlpt\b|japanese\s+language\s+proficiency\s+test", name, re.IGNORECASE):
        level_match = re.search(r"\bn([1-5])\b", name, re.IGNORECASE)
        level = f"JLPT N{level_match.group(1)}" if level_match else None
        return {
            "language": "Japanese",
            "test_type": "jlpt",
            "score": None,
            "cefr": None,
            "proficiency": level.lower() if level else None,
            "language_skills": ["listening", "reading"] if level else [],
        }
    if re.search(r"\btopik\b", name, re.IGNORECASE):
        level_match = re.search(r"\btopik\b(?:\s+(?:i|ii))?\s*(?:level|cấp|cấp độ)?\s*([1-6])\b", name, re.IGNORECASE)
        num = int(level_match.group(1)) if level_match else None
        skills = ["listening", "reading", "writing"] if num and num >= 3 else (["listening", "reading"] if num else [])
        return {
            "language": "Korean",
            "test_type": "topik",
            "score": num,
            "cefr": None,
            "proficiency": f"topik {num}" if num else None,
            "language_skills": skills,
        }
    if re.search(r"\bhsk\b", name, re.IGNORECASE):
        level_match = re.search(r"\bhsk\s*(?:level|cấp|cấp độ)?\s*([1-9])\b", name, re.IGNORECASE)
        num = int(level_match.group(1)) if level_match else None
        skills = ["listening", "reading", "writing"] if num and num >= 3 else (["listening", "reading"] if num else [])
        return {
            "language": "Chinese",
            "test_type": "hsk",
            "score": num,
            "cefr": None,
            "proficiency": f"hsk {num}" if num else None,
            "language_skills": skills,
        }
    if re.search(r"\b(?:delf|dalf)\b", name, re.IGNORECASE):
        cefr_match = _INLINE_CEFR.search(name)
        cefr = cefr_match.group(1).lower() if cefr_match else None
        return {
            "language": "French",
            "test_type": "delf/dalf",
            "score": None,
            "cefr": cefr,
            "proficiency": None,
            "language_skills": _FOUR_SKILLS if cefr else [],
        }
    if re.search(r"\bgoethe\b", name, re.IGNORECASE):
        cefr_match = _INLINE_CEFR.search(name)
        cefr = cefr_match.group(1).lower() if cefr_match else None
        return {
            "language": "German",
            "test_type": "goethe",
            "score": None,
            "cefr": cefr,
            "proficiency": None,
            "language_skills": _FOUR_SKILLS if cefr else [],
        }
    return None


def language_certificate_evidence(certificate: dict) -> dict | None:
    """Parse any recognized language certificate into structured language evidence."""
    ielts = ielts_language_evidence(certificate)
    if ielts is not None:
        return {"language": "English", "proficiency": None, **ielts}
    toeic = toeic_language_evidence(certificate)
    if toeic is not None:
        return {"language": "English", "proficiency": None, **toeic}
    for parser in (_toefl_evidence, _vstep_aptis_pte_cambridge, _non_english_certificate):
        parsed = parser(certificate)
        if parsed is not None:
            return parsed
    return None
