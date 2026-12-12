"""Source-backed recovery of functional language requirements without CEFR guesses."""
import re
from src.common.language_capabilities import language_mentions, language_skills


def is_language_waived(text: str) -> bool:
    return bool(re.search(r"không\s+(?:yêu cầu|bắt buộc|cần)|not\s+(?:required|necessary)", text, re.IGNORECASE))


def recover_source_languages(payload: dict, lines: list[tuple[str, str]]) -> None:
    requirements = payload.setdefault("requirements", [])
    recovered = set()
    for priority, line in lines:
        for language, segment in language_mentions(line):
            if is_language_waived(segment):
                continue
            recovered.add((priority, language))
            target = next((r for r in requirements if r.get("criterion") == "languages"
                           and str(r.get("language") or "").casefold() == language.casefold()
                           and r.get("priority") == priority), None)
            if target is None:
                target = {"id":f"source-language-{len(requirements)+1}", "criterion":"languages",
                          "priority":priority, "name":language, "language":language}
                requirements.append(target)
            target["language_skills"] = sorted(set(target.get("language_skills") or []) | language_skills(segment))
    # Qualifications now have scoreable language rows. Other soft-skill review
    # rows without a language mention remain untouched.
    payload["review_requirements"] = [r for r in payload.get("review_requirements", []) if not any(
        (r.get("priority"), language) in recovered for language, _ in language_mentions(str(r.get("text") or "")))]


def consolidate_languages(payload: dict) -> None:
    """Union abilities only for the same language, priority and numeric condition."""
    retained, groups = [], {}
    for row in payload.get("requirements", []):
        if row.get("criterion") != "languages":
            retained.append(row)
            continue
        mentions = language_mentions(str(row.get("language") or ""))
        language = mentions[0][0] if mentions else str(row.get("language") or "").strip()
        level = row.get("language_level")
        level_key = (
            (str(level.get("system") or "").casefold(), str(level.get("value") or "").casefold())
            if isinstance(level, dict) else None
        )
        key = (language.casefold(), row.get("priority"), row.get("minimum_cefr"),
               str(row.get("score_type") or "").casefold(), row.get("minimum_score"), level_key)
        if key not in groups:
            groups[key] = row
            row["language"] = language
            retained.append(row)
        else:
            target = groups[key]
            target["language_skills"] = sorted(set(target.get("language_skills") or [])
                                               | set(row.get("language_skills") or []))
    payload["requirements"] = retained
