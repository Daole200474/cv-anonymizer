"""Literal language and functional-skill vocabulary shared by extract/scoring."""
import re

LANGUAGES = {
    "English": ("english", "tiếng anh"), "Vietnamese": ("vietnamese", "tiếng việt"),
    "Japanese": ("japanese", "tiếng nhật"), "Korean": ("korean", "tiếng hàn"),
    "Chinese": ("chinese", "tiếng trung"), "German": ("german", "tiếng đức"),
    "French": ("french", "tiếng pháp"), "Spanish": ("spanish", "tiếng tây ban nha"),
}
SKILL_LABELS = {"communication":"Giao tiếp", "listening":"Nghe", "speaking":"Nói",
                "reading":"Đọc hiểu", "writing":"Viết"}
_NAMES = {alias:name for name, aliases in LANGUAGES.items() for alias in aliases}
_LANGUAGE_PATTERN = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, _NAMES)) + r")(?!\w)", re.IGNORECASE)
_PATTERNS = {
    "communication": r"giao\s*tiếp|communicat\w*|conversational|conversation",
    "listening": r"\bnghe\b|\blisten\w*\b",
    "speaking": r"\bnói\b|\bspeak\w*\b|\bspoken\b|\boral\b",
    "reading": r"\bđọc(?:\s*hiểu)?\b|\bread\w*\b",
    "writing": r"\bviết\b|\bwrit\w*\b|\bwritten\b",
}


def language_mentions(text: str) -> list[tuple[str, str]]:
    matches = list(_LANGUAGE_PATTERN.finditer(str(text)))
    distinct = {_NAMES[match.group().casefold()] for match in matches}
    result = []
    for index, match in enumerate(matches):
        name = _NAMES[match.group().casefold()]
        # One named language owns its whole statement. Multi-language lines
        # retain forward segments to avoid mixing their skills/thresholds.
        segment = text if len(distinct) == 1 else text[match.start():matches[index+1].start() if index+1 < len(matches) else len(text)]
        result.append((name, segment))
    return result


def language_skills(text: str) -> set[str]:
    result = set()
    for skill, pattern in _PATTERNS.items():
        for match in re.finditer(pattern, str(text), re.IGNORECASE):
            prefix = str(text)[max(0, match.start()-24):match.start()]
            if re.search(r"(?:không|chưa|cannot|can't|unable to|no|not)\s+(?:thể\s+|có\s+|biết\s+|good\s+at\s+)?$", prefix, re.IGNORECASE):
                continue
            result.add(skill)
    return result


def expanded_skills(skills: set[str]) -> set[str]:
    skills = set(skills)
    if "communication" in skills:
        skills.update(("listening", "speaking"))
    if {"listening", "speaking"} <= skills:
        skills.add("communication")
    return skills


def expand_language_requirements(requirements: list[dict]) -> list[dict]:
    """Use identical atomic language IDs in scoring and JD presentation.

    Canonical extraction can consolidate duplicate source rows. Independent
    abilities are evaluated separately, with the original numeric constraint
    and priority retained on every ability. Caller-owned records are unchanged.
    """
    expanded = []
    used_ids = {str(item.get("id")) for item in requirements if isinstance(item, dict)}
    for item in requirements:
        abilities = sorted(set(item.get("language_skills") or [])) if isinstance(item, dict) else []
        if not isinstance(item, dict) or item.get("criterion") != "languages" or len(abilities) < 2:
            expanded.append(item)
            continue
        for ability in abilities:
            child_id = f"{item['id']}::language::{ability}"
            while child_id in used_ids:
                child_id += ":child"
            used_ids.add(child_id)
            expanded.append({**item, "id": child_id, "language_skills": [ability]})
    return expanded
