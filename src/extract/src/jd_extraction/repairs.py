"""Conservative repairs for source-bounded JD criteria."""

from __future__ import annotations

import re
from typing import Any
from src.common.language_capabilities import language_skills, language_mentions, LANGUAGES
from .languages import is_language_waived


def _key(value: str) -> str:
    return " ".join(re.findall(r"\w+", value.casefold()))


_TEST_TYPES = {"functional", "integration", "regression", "api"}
_SYSTEM_PATTERNS = (
    (re.compile(r"\b(?:real[ -]?time|thời\s*gian\s*thực)\b", re.IGNORECASE), "Real-time Data Testing"),
    (re.compile(r"\b(?:multi[ -]?service|nhiều\s*dịch\s*vụ)\b", re.IGNORECASE), "Multi-service Integration Testing"),
    (re.compile(r"\b(?:high[ -]?traffic|lượng\s*truy\s*cập\s*biến\s*động)\b", re.IGNORECASE), "High-traffic System Testing"),
    (re.compile(r"\b(?:distributed\s+systems?|hệ\s*thống\s*phân\s*tán)\b", re.IGNORECASE), "Distributed Systems Testing"),
    (re.compile(r"\bevent[ -]?driven\b", re.IGNORECASE), "Event-driven Architecture"),
)
_DOMAIN = re.compile(r"\b(?:financial|finance|fintech|banking|securities|chứng\s*khoán|ngân\s*hàng|tài\s*chính)\b", re.IGNORECASE)
_DOMAIN_WORDS = set("financial finance fintech banking bank digital securities product products system systems testing test experience in with of or and the domain industry familiarity knowledge có kinh nghiệm kiểm thử sản phẩm chứng khoán ngân hàng số hệ thống tài chính hoặc và trong lĩnh vực về từng".split())
_SYSTEM_WORDS = set("real time data flow high traffic system systems testing test distributed multi service services integration integrated and or experience event driven architecture".split())


def _domain_keys(text: str) -> set[str]:
    aliases = {"financial": "finance", "tài chính": "finance", "ngân hàng": "banking", "chứng khoán": "securities"}
    return {aliases.get(_key(match.group()), _key(match.group())) for match in _DOMAIN.finditer(text)}


def _plain_skill(item: Any) -> bool:
    return (isinstance(item, dict) and item.get("criterion") == "skills"
            and not item.get("alternatives") and not item.get("domain")
            and not any(item.get(field) is not None for field in (
                "minimum_years", "minimum_matches", "minimum_score", "minimum_cefr")))


def _skill_names(label: str) -> list[str]:
    key = _key(label)
    words = key.split()
    types = [word for word in words if word not in {"and", "testing"}]
    if words and words[-1] == "testing" and types and all(word in _TEST_TYPES for word in types):
        return [f"{word.upper() if word == 'api' else word.title()} Testing" for word in types]
    if key in {"test planning and test case design", "test planning test case design"}:
        return ["Test Planning", "Test Case Design"]
    if key in {"test planning", "test case design"}:
        return [key.title()]
    if key in {_key(name) for _, name in _SYSTEM_PATTERNS}:
        return [name for _, name in _SYSTEM_PATTERNS if _key(name) == key]
    return []


def normalize_qa_skill_lists(payload: dict[str, Any]) -> None:
    """Expand plain testing lists without duplicating their atomic criteria.

    Choice groups and criteria carrying extra constraints remain untouched.
    """
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    expanded = []
    for item in requirements:
        if not _plain_skill(item):
            expanded.append(item)
            continue
        label = str(item.get("canonical_name") or item.get("name") or "")
        names = _skill_names(label)
        if not names:
            expanded.append(item)
            continue
        for index, label in enumerate(names):
            req_id = item.get("id") if len(names) == 1 else f"{item.get('id', 'testing')}-{index + 1}"
            expanded.append({**item, "id": req_id,
                             "name": label, "canonical_name": label})
    # Only recognized atomic QA skills with the same priority are collapsed.
    seen = set()
    retained = []
    for item in expanded:
        if _plain_skill(item):
            label = _key(str(item.get("canonical_name") or item.get("name") or ""))
            if _skill_names(label):
                signature = (item.get("priority"), label)
                if signature in seen:
                    continue
                seen.add(signature)
        retained.append(item)
    payload["requirements"] = retained


def recover_system_testing_skills(
    payload: dict[str, Any], requirement_lines: list[tuple[str, str]],
) -> None:
    """Replace overlapping system labels with only the capabilities in source requirements."""
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    profile = payload.get("job_profile") or {}
    testing_role = bool(re.search(r"\b(?:qa|qc|test\w*)\b|kiểm\s*thử", " ".join(
        str(profile.get(key) or "") for key in ("title", "role")), re.IGNORECASE))
    explicit = {(priority, name) for priority, line in requirement_lines
                for pattern, name in _SYSTEM_PATTERNS if pattern.search(line)
                and ("Testing" not in name or testing_role
                     or re.search(r"\btest\w*\b|kiểm\s*thử", line, re.IGNORECASE))}
    if not explicit:
        return
    grouped = {(item.get("priority"), name) for item in requirements if isinstance(item, dict)
               for option in (item.get("alternatives") or []) for pattern, name in _SYSTEM_PATTERNS
               if pattern.search(str(option))}
    retained = []
    for item in requirements:
        label = str(item.get("canonical_name") or item.get("name") or "") if isinstance(item, dict) else ""
        known_label = bool(_key(label)) and set(_key(label).split()).issubset(_SYSTEM_WORDS)
        if _plain_skill(item) and known_label and any(pattern.search(label) for pattern, _ in _SYSTEM_PATTERNS):
            continue
        retained.append(item)
    for priority, name in sorted(explicit - grouped):
        quote = next(line for p, line in requirement_lines if p == priority and any(
            candidate == name and pattern.search(line) for pattern, candidate in _SYSTEM_PATTERNS))
        retained.append({"id": f"system-testing-{len(retained) + 1}", "criterion": "skills",
                         "priority": priority, "name": name, "canonical_name": name, "source_quote": quote})
    payload["requirements"] = retained


def move_industry_experience_to_review(
    payload: dict[str, Any], requirement_lines: list[tuple[str, str]],
) -> None:
    """Keep unquantified industry experience out of technical skill scoring."""
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    review = payload.setdefault("review_requirements", [])
    retained = []
    for item in requirements:
        label = str(item.get("canonical_name") or item.get("name") or "") if isinstance(item, dict) else ""
        words = set(_key(label).split())
        if not (_plain_skill(item) and _DOMAIN.search(label)
                and words.issubset(_DOMAIN_WORDS)
                and (words.intersection({"experience", "familiarity", "knowledge"}) or "kinh nghiệm" in _key(label))):
            retained.append(item)
            continue
        domains = _domain_keys(label)
        candidates = [(priority, line.strip(" -*\t")) for priority, line in requirement_lines
                      if domains.intersection(_domain_keys(line))
                      and re.search(r"kinh\s*nghiệm|experience|familiarity|knowledge", line, re.IGNORECASE)]
        source = max(candidates, key=lambda candidate: (
            len(domains.intersection(_domain_keys(candidate[1]))), candidate[0] == item.get("priority")), default=None)
        priority, text = source or (item.get("priority", "required"), str(item.get("name") or label))
        existing = next((existing for existing in review
                         if existing.get("text") == text and existing.get("priority") == priority), None)
        if existing is not None:
            existing["category"] = "domain_context"
        else:
            review.append({"id": item.get("id"), "category": "domain_context",
                           "priority": priority, "text": text})
    payload["requirements"] = retained


def repair_inherited_experience_years(
    payload: dict[str, Any], requirement_lines: list[tuple[str, str]],
) -> None:
    """Remove inherited years only when a label directly matches an unbounded subclause.

    This deliberately avoids guessing relationships from translated labels.
    Explicit durations in the subclause are always preserved.
    """
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    duration = re.compile(r"\d+(?:[.,]\d+)?\s*(?:[-–]\s*\d+\s*)?(?:năm|tháng|years?|months?)\b", re.IGNORECASE)
    for priority, line in requirement_lines:
        clauses = re.split(r",?\s*\b(?:trong đó|including|of which)\b\s*", line, maxsplit=1, flags=re.IGNORECASE)
        if len(clauses) != 2 or not duration.search(clauses[0]) or duration.search(clauses[1]):
            continue
        clause_key = _key(clauses[1])
        for item in requirements:
            if not isinstance(item, dict) or item.get("criterion") != "experience" or item.get("minimum_years") is None:
                continue
            label = _key(str(item.get("name") or item.get("domain") or ""))
            if len(label.split()) < 4 or label not in clause_key:
                continue
            if any(other_line != line and duration.search(other_line) and label in _key(other_line)
                   for _, other_line in requirement_lines):
                continue
            item["minimum_years"] = None
            item["name"] = clauses[1].strip(" ,.;")
            item["priority"] = priority



_LANGUAGE_ALIASES = {name.casefold():aliases for name, aliases in LANGUAGES.items()}


def ground_language_requirements(payload: dict[str, Any], lines: list[tuple[str, str]]) -> None:
    """Ground numeric thresholds; retain functional abilities without inventing CEFR."""
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    retained = []
    for item in requirements:
        if not isinstance(item, dict) or item.get("criterion") != "languages":
            retained.append(item)
            continue
        language = str(item.get("language") or item.get("name") or "").casefold().strip()
        aliases = next((values for values in _LANGUAGE_ALIASES.values() if language in values), (language,))
        source = []
        all_aliases = [alias for names in _LANGUAGE_ALIASES.values() for alias in names]
        language_pattern = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, all_aliases)) + r")(?!\w)", re.IGNORECASE)
        for priority, line in lines:
            mentions = list(language_pattern.finditer(line))
            for index, mention in enumerate(mentions):
                if mention.group().casefold() not in aliases:
                    continue
                end = mentions[index + 1].start() if index + 1 < len(mentions) else len(line)
                source.append((priority, line if len(mentions) == 1 else line[mention.start():end].strip(" ,;")))
        # A test name identifies its language even if the language word is omitted.
        exam = str(item.get("score_type") or "").strip()
        exams = {"english": {"ielts", "toeic", "toefl"}, "japanese": {"jlpt"},
                 "korean": {"topik"}, "chinese": {"hsk"}}
        if exam.casefold() in exams.get(language, set()):
            source += [(priority, line) for priority, line in lines
                       if re.search(r"\b" + re.escape(exam) + r"\b", line, re.IGNORECASE)]
        source = [(priority, text) for priority, text in source if not is_language_waived(text)]
        source = [row for row in source if row[0] == item.get("priority")] or source
        level = str(item.get("minimum_cefr") or "").strip()
        score = item.get("minimum_score")
        level_supported = bool(level and any(re.search(
            r"(?<!\w)" + re.escape(level) + r"(?!\w)", line, re.IGNORECASE) for _, line in source))
        score_supported = False
        if score is not None and exam:
            try:
                expected = float(score)
                score_supported = any(
                    re.search(r"\b" + re.escape(exam) + r"\b", line, re.IGNORECASE)
                    and any(float(value.replace(",", ".")) == expected
                            for value in re.findall(r"\d+(?:[.,]\d+)?", line))
                    for _, line in source)
            except (ValueError, TypeError):
                pass
        explicit_level = next((match.group(0).upper() for _, line in source
                               if (match := re.search(r"\b(?:[ABC][12]|N[1-5])\b", line, re.IGNORECASE))), None)
        explicit_score = any(re.search(r"\b(?:IELTS|TOEIC|TOEFL)\b.{0,45}?\d", line, re.IGNORECASE)
                             for _, line in source)
        if explicit_level and not level_supported:
            item["minimum_cefr"] = explicit_level
            level_supported = True
        item["language_skills"] = sorted(set().union(*(language_skills(text) for _, text in source)))
        mentions = language_mentions(language)
        if mentions:
            item["language"] = mentions[0][0]
        if level_supported or score_supported or explicit_score:
            if not level_supported:
                item["minimum_cefr"] = None
            if not score_supported:
                item["minimum_score"] = None
                item["score_type"] = None
            retained.append(item)
            continue
        if not source:
            continue
        priority, text = next((row for row in source if row[0] == item.get("priority")), source[0])
        item.update(priority=priority, minimum_cefr=None, minimum_score=None, score_type=None,
                    language_skills=sorted(language_skills(text)))
        retained.append(item)
    payload["requirements"] = retained


def repair_nested_education(payload: dict[str, Any], lines: list[tuple[str, str]]) -> None:
    """Keep a completed-degree constraint AND its nested acceptable majors.

    Putting only the major names into alternatives would bypass the degree
    threshold in scoring. Other eligibility structures remain untouched.
    """
    for _, source in lines:
        parent, *children = source.splitlines()
        if not children or not re.search(r"chuyên\s*ngành|\bmajors?\b|degree\s+in", parent, re.IGNORECASE):
            continue
        degree = re.search(r"(?:cao\s*đẳng|đại\s*học|cử\s*nhân|thạc\s*sĩ|tiến\s*sĩ|college|bachelor(?:'?s)?|master(?:'?s)?)(?:\s*(?:/|or|hoặc)\s*(?:cao\s*đẳng|đại\s*học|cử\s*nhân|thạc\s*sĩ|tiến\s*sĩ|college|bachelor(?:'?s)?|master(?:'?s)?))*", parent, re.IGNORECASE)
        if not degree or not re.search(r"tốt\s*nghiệp|completed|degree", parent, re.IGNORECASE):
            continue
        majors = [re.sub(r"^(?:[-*•]|\d+[.)])\s*", "", child.strip()).strip(" .") for child in children]
        for item in payload.get("requirements", []):
            quote = str(item.get("source_quote") or "")
            if item.get("criterion") == "education" and _key(quote) == _key(source):
                degree_label = re.sub(r"\bcollege\b", "Associate", degree.group(), flags=re.IGNORECASE)
                item.update(degree=degree_label, major=" or ".join(majors), alternatives=[], minimum_matches=None)


def repair_source_priorities(payload: dict[str, Any], lines: list[tuple[str, str]]) -> None:
    """Use a literal source quote to ground priority; never trust invented evidence.

    Quotes are transient model metadata and are not part of the canonical JD.
    Mixed clauses keep their model priority when the preference scope is unclear.
    """
    preferred = re.compile(r"\b(?:preferred|preferable|preferably|nice[- ]to[- ]have|plus|is\s+(?:a\s+)?plus|is\s+an?\s+advantage)\b|ưu\s*tiên|lợi\s*thế|(?:là\s*)?điểm\s*cộng", re.IGNORECASE)
    def plain(text: str) -> str:
        return " ".join(text.replace("**", "").strip(" -*•\t").split()).casefold()
    for bucket in ("requirements", "review_requirements"):
        collection = payload.get(bucket)
        if not isinstance(collection, list):
            continue
        for item in list(collection):
            if not isinstance(item, dict):
                continue
            has_quote = "source_quote" in item
            quote = str((item.get("source_quote", "") if payload.get("schema_version") == 2 else item.pop("source_quote", "")) or "").strip()
            if not has_quote:
                continue  # Compatibility with injected/local parsers, not Gemini's schema.
            matches = [(priority, line) for priority, line in lines if quote and plain(quote) in plain(line)]
            if not matches:
                collection.remove(item)
                payload.setdefault("uncertain_fields", []).append({
                    "path": bucket, "reason_code": "UNSUPPORTED_REQUIREMENT_SOURCE",
                    "note": "Model item excluded because its quotation was not in a qualification or duty section.",
                })
                continue
            if len({priority for priority, _ in matches}) != 1:
                continue
            priority, source = matches[0]
            if re.match(r"^\[\s*(?:điểm\s*cộng|bonus|preferred|nice[- ]to[- ]have)\s*\]", source.strip(" -*•\t"), re.IGNORECASE):
                priority = "preferred"
                item["priority"] = priority
            criterion = item.get("criterion")
            if criterion == "experience" and item.get("minimum_years") is not None and not re.search(
                r"\b(?:years?|yrs?|months?|năm|tháng)\b", source, re.IGNORECASE):
                # A null duration must not be disguised as a trivially satisfied 0-year criterion.
                item["minimum_years"] = None
                payload.setdefault("uncertain_fields", []).append({
                    "path": "requirements", "reason_code": "UNSUPPORTED_EXPERIENCE_THRESHOLD",
                    "note": "The source did not state a duration; the model threshold was excluded and retained for review only.",
                })
            if item.get("alternatives") and item.get("minimum_matches") is None:
                if re.search(r"\b(?:or|hoặc)\b", quote, re.IGNORECASE):
                    item["minimum_matches"] = 1
                else:
                    # Ambiguous groups remain visible for recruiter review instead of
                    # blocking the whole JD or silently treating every option as mandatory.
                    collection.remove(item)
                    payload.setdefault("review_requirements", []).append({
                        "id": item.get("id"), "category": "qualitative_experience",
                        "priority": priority, "text": quote,
                    })
                    payload.setdefault("uncertain_fields", []).append({
                        "path": "requirements", "reason_code": "AMBIGUOUS_CHOICE_GROUP",
                        "note": "A choice group had no source-supported minimum count; retained for review.",
                    })
                    continue
            logistics = re.search(r"commitment|availability|internship\s+duration|thời\s*gian\s*thực\s*tập|thực\s*tập\s+(?:tối\s*thiểu|ít\s*nhất)|cam\s*kết", quote, re.IGNORECASE)
            student = re.search(r"undergraduate\s+students?|university\s+students?|current\s+students?|final[- ]year\s+students?|sinh\s*viên", source, re.IGNORECASE)
            letter = re.search(r"recommendation\s+letter|giấy\s*giới\s*thiệu", quote, re.IGNORECASE)
            reason = None
            if criterion == "experience" and logistics and not re.search(r"experience|kinh\s*nghiệm", quote, re.IGNORECASE):
                reason = "LOGISTICS_NOT_WORK_EXPERIENCE"
            elif criterion in {"education", "certifications"} and re.search(
                r"\b(?:or|hoặc)\b", source, re.IGNORECASE) and re.search(
                    r"degree|major|đại\s*học|chuyên\s*ngành", source, re.IGNORECASE) and re.search(
                        r"certificat|chứng\s*chỉ|ISTQB|CSTE", source, re.IGNORECASE):
                reason = "CONDITIONAL_CREDENTIAL_REQUIREMENT"
            elif criterion == "education" and student:
                reason = "STUDENT_STATUS_NOT_COMPLETED_DEGREE"
            elif criterion == "certifications" and letter:
                reason = "ADMINISTRATIVE_DOCUMENT_NOT_CERTIFICATION"
            if reason:
                collection.remove(item)
                payload.setdefault("uncertain_fields", []).append({
                    "path": "requirements", "reason_code": reason,
                    "note": "Source qualification is not a scoreable employment, degree or certification threshold.",
                })
                if not logistics and not any(existing.get("text") == source.strip(" -*\t")
                                             for existing in payload.get("review_requirements", [])):
                    payload.setdefault("review_requirements", []).append({
                        "id": item.get("id"), "category": "qualitative_experience",
                        "priority": priority, "text": source.strip(" -*\t"),
                    })
                continue
            if preferred.search(quote):
                # A local marker can qualify only part of a long, mixed clause.
                continue
            if preferred.search(source):
                continue
            item["priority"] = priority


def deduplicate_choice_groups(payload: dict[str, Any]) -> None:
    """A single set of alternatives must not be weighted once per option."""
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    seen = set()
    retained = []
    for item in requirements:
        if isinstance(item, dict) and isinstance(item.get("alternatives"), list) and item["alternatives"]:
            options = tuple(sorted(str(option).casefold().strip() for option in item["alternatives"]))
            constraints = tuple(str(item.get(key)) for key in (
                "criterion", "priority", "minimum_matches", "minimum_years", "experience_scope",
                "domain", "minimum_cefr", "minimum_score", "degree", "major"))
            signature = (options, constraints)
            if signature in seen:
                continue
            seen.add(signature)
        retained.append(item)
    payload["requirements"] = retained
