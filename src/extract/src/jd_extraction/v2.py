"""Source-grounded JD v2 policy. Legacy normalized contracts are not migrated in place."""
from copy import deepcopy
import json
import re

from src.common.competency_taxonomy import competency, technology_spellings
from src.common.language_capabilities import language_mentions


LEVEL_SYSTEMS = {"CEFR", "IELTS", "TOEIC", "JLPT", "TOPIK", "HSK", "descriptive"}
_ENV = re.compile(r"^(?:development environment|technical environment|tech stack|our stack|technology stack|môi trường (?:công nghệ|kỹ thuật)|công nghệ sử dụng)\s*:?$", re.I)
_BOUNDARY = re.compile(r"^(?:requirements?|qualifications?|required skills|must[- ]have|nice[- ]to[- ]have|preferred|responsibilities|job description|benefits|education|experience|skills|languages?|certifications?|your skills and experience|required qualifications.*|preferred qualifications.*|yêu cầu(?: ứng viên| công việc)?|học vấn|kinh nghiệm|kỹ năng|ngoại ngữ|chứng chỉ|ưu tiên|mô tả công việc|quyền lợi)\s*:?$", re.I)
_PREFERRED = re.compile(r"ưu tiên|lợi thế|điểm cộng|prefer(?:red|ably|able)?|nice[- ]to[- ]have|\bplus\b|advantage", re.I)


def key(value: object) -> str:
    return " ".join(str(value or "").casefold().split()).strip(" -*•:")


def environment_lines(text: str) -> list[str]:
    lines, active = [], False
    for raw in text.splitlines():
        line = raw.strip().strip("#* ").rstrip(":")
        heading, separator, content = line.partition(":")
        if separator and _ENV.fullmatch(heading.strip()):
            active = True
            if content.strip():
                lines.append(content.strip())
            continue
        if _ENV.fullmatch(line):
            active = True
        elif _BOUNDARY.fullmatch(line):
            active = False
        elif active and line:
            lines.append(raw.strip())
    return lines


def qualification_lines(text: str, existing: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Retain explicit sections; support unheaded candidate statements conservatively."""
    environment = {key(line) for line in environment_lines(text)}
    existing = [(priority, line) for priority, line in existing if key(line) not in environment]
    if existing:
        return existing
    output, non_requirement = [], False
    for raw in text.splitlines():
        line = raw.strip().strip("#* ").rstrip(":")
        if _ENV.fullmatch(line) or re.match(r"^(?:responsibilities|job description|mô tả công việc)\s*:?$", line, re.I):
            non_requirement = True
            continue
        if _BOUNDARY.fullmatch(line):
            non_requirement = False
            continue
        if not non_requirement and (re.match(r"^(?:must\b|required\b|proficien\w*\b|strong\b|good\b|experience (?:with|in)\b|at least\b|\d+\s*(?:years?|months?)\b|bachelor|master|có (?:kinh nghiệm|khả năng)|thành thạo|biết sử dụng|tốt nghiệp|ưu tiên|ít nhất|tối thiểu)", line, re.I) or re.search(r"\b(?:is|are)\s+required\b", line, re.I)):
            output.append(("preferred" if _PREFERRED.search(line) else "required", raw.strip()))
    return output


def diagnostic(payload: dict, code: str, note: str, *, severity="warning", path="requirements", requirement_id=None) -> None:
    item = {"path": path, "reason_code": code, "note": note, "severity": severity}
    if requirement_id:
        item["requirement_id"] = requirement_id
    payload.setdefault("uncertain_fields", []).append(item)


def recover_named_technologies(payload: dict, lines: list[tuple[str, str]]) -> None:
    """Literal fallback only in candidate qualifications, never duties or examples."""
    requirements = payload.setdefault("requirements", [])
    spellings = technology_spellings()
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(name) for name in sorted(spellings, key=len, reverse=True)) + r")(?!\w)", re.I)
    canonical = {name.casefold(): value for name, value in spellings.items()}
    for priority, quote in lines:
        if re.search(r"\b(?:not|without|never|degree|bachelor|master|such as|e\.g\.)\b|không|tốt nghiệp|ví dụ|chẳng hạn|\bnhư\b", quote, re.I):
            continue
        names = list(dict.fromkeys(canonical[match.group().casefold()] for match in pattern.finditer(quote)))
        covered = {key(competency(value)[0]) for row in requirements for value in
                   [row.get("canonical_name"), row.get("name"), row.get("domain"), *(row.get("alternatives") or [])] if value}
        covered |= {key(competency(value)[0]) for values in payload.get("source", {}).get("requirement_examples", {}).values() for value in values}
        if any(key(row.get("canonical_name")) == "sql querying" for row in requirements):
            covered.add("sql")
        missing = [name for name in names if key(name) not in covered]
        if not missing:
            continue
        if re.search(r"\b(?:or|hoặc)\b", quote, re.I):
            if len(missing) != len(names) or len(names) < 2 or re.search(r"\b(?:and|và)\b|;", quote, re.I):
                continue
            count = re.search(r"(?:at least|ít nhất)\s+(\d+)", quote, re.I)
            minimum = int(count[1]) if count else 1
            if minimum <= len(names):
                requirements.append({"id": f"source-choice-{len(requirements)+1}", "criterion": "tools", "priority": priority,
                                     "name": " or ".join(names), "alternatives": names, "minimum_matches": minimum, "source_quote": quote})
        else:
            for name in missing:
                requirements.append({"id": f"source-technology-{len(requirements)+1}", "criterion": "tools", "priority": priority,
                                     "name": name, "canonical_name": name, "source_quote": quote})


def normalize_level(raw: object) -> dict | None:
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) != {"system", "value"}:
        raise ValueError("language_level must contain system and value")
    system, value = raw["system"], str(raw["value"]).strip()
    if system not in LEVEL_SYSTEMS or not value:
        raise ValueError("Invalid language_level system or value")
    patterns = {"CEFR": r"[ABC][12]", "JLPT": r"N[1-5]", "TOPIK": r"[1-6]", "HSK": r"[1-9]"}
    if system in patterns and not re.fullmatch(patterns[system], value, re.I):
        raise ValueError(f"Invalid {system} language level")
    if system in {"IELTS", "TOEIC"}:
        number = float(value)
        if not 0 <= number <= (9 if system == "IELTS" else 990):
            raise ValueError(f"Invalid {system} language score")
    return {"system": system, "value": value.upper() if system in {"CEFR", "JLPT"} else value}


def _traces(item: dict, lines: list[tuple[str, str]], patterns=()) -> list[dict]:
    quote = key(item.get("source_quote"))
    if quote:
        matches = [(p, text) for p, text in lines if quote in key(text)]
    else:
        match = re.match(r"u(\d+)-", str(item.get("id") or ""))
        matches = [lines[int(match[1]) - 1]] if match and 0 < int(match[1]) <= len(lines) else []
        if not matches:
            labels = [key(item.get(field)) for field in ("name", "canonical_name", "domain", "degree", "major", "text") if item.get(field)]
            labels += [key(value) for value in item.get("alternatives") or []]
            matches = [(p, text) for p, text in lines if any(
                re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", key(text)) for label in labels)]
            if not matches:
                for pattern, _, name in patterns:
                    if key(name) in labels:
                        matches += [(p, text) for p, text in lines if pattern.search(text)]
            if not matches and "sql querying" in labels:
                matches = [(p, text) for p, text in lines if re.search(r"\bsql\s+quer(?:y|ies|ying)\b|truy\s*vấn\s+sql", text, re.I)]
            if item.get("criterion") == "languages":
                matches = [(p, text) for p, text in lines if any(
                    key(language) == key(item.get("language")) for language, _ in language_mentions(text))]
            if item.get("criterion") == "experience" and not matches:
                possible = [(p, text) for p, text in lines if re.search(r"\d.{0,15}(?:years?|months?|năm|tháng)\b", text, re.I)]
                if len(possible) == 1:
                    matches = possible
        if len({p for p, _ in matches}) > 1 and item.get("priority") in {"required", "preferred"}:
            matches = [(p, text) for p, text in matches if p == item["priority"]]
    return [{"source_section": p, "source_quote": text} for p, text in matches]


def _signature(item: dict, *, priority=True, duration=True) -> str:
    fields = ("criterion", "canonical_name", "name", "experience_scope", "domain", "degree", "major", "language",
              "language_level", "language_skills", "score_type", "minimum_score", "alternatives", "minimum_matches")
    data = {field: item.get(field) for field in fields}
    # A canonical name identifies a label; display spelling is not a constraint.
    if item.get("canonical_name"):
        data.pop("name")
    if priority:
        data["priority"] = item.get("priority")
    if duration:
        data["minimum_years"] = item.get("minimum_years")
    if data.get("alternatives"):
        data["alternatives"] = sorted(key(value) for value in data["alternatives"])
    return json.dumps(data, sort_keys=True, ensure_ascii=False).casefold()


def _deduplicate(payload: dict) -> None:
    retained, same_priority = [], {}
    audit = payload.setdefault("source", {}).setdefault("requirement_merges", [])
    for item in payload["requirements"]:
        signature = _signature(item, duration=False)
        previous = same_priority.get(signature)
        if previous is None:
            same_priority[signature] = item
            retained.append(item)
            continue
        previous["minimum_years"] = max(previous.get("minimum_years") or 0, item.get("minimum_years") or 0) or None
        previous["source_quotes"] += [trace for trace in item["source_quotes"] if trace not in previous["source_quotes"]]
        audit.append({"kept_id": previous["id"], "removed_id": item["id"], "reason": "same_priority_and_scope", "source_quotes": item["source_quotes"]})
    required = {_signature(item, priority=False): item for item in retained if item["priority"] == "required"}
    output = []
    for item in retained:
        stronger = required.get(_signature(item, priority=False)) if item["priority"] == "preferred" else None
        if stronger:
            stronger["source_quotes"] += [trace for trace in item["source_quotes"] if trace not in stronger["source_quotes"]]
            audit.append({"kept_id": stronger["id"], "removed_id": item["id"], "reason": "identical_required_condition", "source_quotes": item["source_quotes"]})
        else:
            output.append(item)
    durations = {(item["priority"], key(competency(item.get("domain"))[0])): item for item in output
                 if item.get("criterion") == "experience" and item.get("experience_scope") == "evidence_scoped" and item.get("minimum_years") is not None}
    retained = []
    for item in output:
        stronger = durations.get((item["priority"], key(item.get("canonical_name") or item.get("name")))) if item.get("criterion") in {"skills", "tools"} and not item.get("alternatives") else None
        if stronger:
            stronger["source_quotes"] += [trace for trace in item["source_quotes"] if trace not in stronger["source_quotes"]]
            audit.append({"kept_id": stronger["id"], "removed_id": item["id"], "reason": "same_priority_scoped_duration_subsumes_familiarity", "source_quotes": item["source_quotes"]})
        else:
            retained.append(item)
    payload["requirements"] = retained


def _combine_simple_choices(payload: dict) -> None:
    groups = {}
    for row in payload["requirements"]:
        quote = row["source_quote"]
        if row["criterion"] in {"skills", "tools"} and not row.get("alternatives") and re.search(r"\b(?:or|hoặc)\b", quote, re.I) and not re.search(r"\b(?:and|và)\b|;", quote, re.I):
            groups.setdefault((row["criterion"], row["priority"], quote), []).append(row)
    removed = set()
    for rows in groups.values():
        if len(rows) < 2:
            continue
        first = rows[0]
        count = re.search(r"(?:at least|ít nhất)\s+(\d+)", first["source_quote"], re.I)
        minimum = int(count[1]) if count else 1
        if minimum > len(rows):
            continue
        first.update(alternatives=list(dict.fromkeys(row.get("canonical_name") or row["name"] for row in rows)), minimum_matches=minimum)
        removed.update(id(row) for row in rows[1:])
        payload["source"].setdefault("requirement_merges", []).append({"kept_id": first["id"], "removed_ids": [row["id"] for row in rows[1:]], "reason": "explicit_or_choice", "source_quotes": first["source_quotes"]})
    payload["requirements"] = [row for row in payload["requirements"] if id(row) not in removed]


def finalize_v2(payload: dict, lines: list[tuple[str, str]], source_text: str, patterns=()) -> None:
    payload["schema_version"] = 2
    source = payload.setdefault("source", {})
    source["environment"] = environment_lines(source_text)
    environment = {key(line) for line in source["environment"]}
    payload["responsibilities"] = [line for line in payload.get("responsibilities", [])
                                   if key(line) not in environment and not _ENV.fullmatch(str(line).strip("#* :"))]
    source["qualification_units"] = [{"source_section": priority, "source_quote": text} for priority, text in lines]
    source["excluded_requirements"] = []
    retained = []
    for raw in payload.get("requirements", []):
        item = deepcopy(raw)
        traces = _traces(item, lines, patterns)
        if not traces or str(item.get("id", "")).startswith("duty-technical-"):
            source["excluded_requirements"].append({"requirement": item, "reason": "not_grounded_in_candidate_requirements"})
            diagnostic(payload, "UNSUPPORTED_REQUIREMENT_SOURCE", "A model item was excluded because no candidate qualification supports it.", requirement_id=item.get("id"))
            continue
        priorities = {trace["source_section"] for trace in traces}
        if len(priorities) > 1 and not item.get("source_quote"):
            source["excluded_requirements"].append({"requirement": item, "reason": "ambiguous_source_priority"})
            diagnostic(payload, "AMBIGUOUS_REQUIREMENT_PRIORITY", "The source supports incompatible priorities; the item is excluded.", severity="blocking", requirement_id=item.get("id"))
            continue
        section = traces[0]["source_section"]
        quote = str(item.get("source_quote") or traces[0]["source_quote"])
        if section == "preferred":
            item["priority"] = "preferred"
        elif item.get("priority") != "preferred" or not _PREFERRED.search(quote):
            item["priority"] = "required"
        item.update(source_section=section, source_quote=traces[0]["source_quote"], source_quotes=traces)
        if item.get("criterion") in {"skills", "tools"}:
            canonical, kind = competency(item.get("canonical_name") or item.get("name"))
            item["canonical_name"] = canonical
            if kind:
                item["criterion"] = kind
            if item.get("alternatives"):
                options = [competency(value) for value in item["alternatives"]]
                kinds = {kind for _, kind in options if kind}
                if len(kinds) > 1:
                    diagnostic(payload, "MIXED_CHOICE_TAXONOMY", "A choice mixes concepts and technologies; excluded pending clarification.", requirement_id=item.get("id"))
                    source["excluded_requirements"].append({"requirement": item, "reason": "mixed_choice_taxonomy"})
                    continue
                item["alternatives"] = [name for name, _ in options]
                if kinds:
                    item["criterion"] = next(iter(kinds))
            if item.get("minimum_years") is not None:
                item.update(criterion="experience", domain=canonical, experience_scope="evidence_scoped")
        if item.get("criterion") == "languages":
            level = item.get("language_level")
            if level is None and item.get("minimum_cefr"):
                raw_level = str(item["minimum_cefr"])
                system = "CEFR" if re.fullmatch(r"[ABC][12]", raw_level, re.I) else ("JLPT" if re.fullmatch(r"N[1-5]", raw_level, re.I) else "descriptive")
                level = {"system": system, "value": raw_level}
            if level is None:
                match = re.search(r"\b(JLPT|TOPIK|HSK)\s*(?:level\s*)?(N?[1-9])\b", quote, re.I)
                if match:
                    level = {"system": match[1].upper(), "value": match[2].upper()}
            if level is None and item.get("score_type") and item.get("minimum_score") is not None:
                level = {"system": str(item["score_type"]).upper(), "value": str(item["minimum_score"])}
            try:
                level = normalize_level(level)
            except (ValueError, TypeError):
                diagnostic(payload, "INVALID_LANGUAGE_LEVEL", "Unrecognized language level; retained for review.", requirement_id=item.get("id"))
                level = {"system": "descriptive", "value": str(item.get("language_level") or item.get("minimum_cefr"))}
            if level and level["system"] == "descriptive":
                payload.setdefault("review_requirements", []).append({"id": item["id"], "category": "qualitative_experience", "priority": item["priority"], "text": item["source_quote"], **{field: item[field] for field in ("source_quote", "source_section", "source_quotes")}})
                diagnostic(payload, "UNSUPPORTED_LANGUAGE_LEVEL", "Descriptive proficiency has no approved comparison rule; reference only.", requirement_id=item.get("id"))
                continue
            item["language_level"] = level
            item["minimum_cefr"] = level["value"] if level and level["system"] == "CEFR" else None
            if level and level["system"] in {"IELTS", "TOEIC"}:
                item.update(score_type=level["system"], minimum_score=float(level["value"]))
        retained.append(item)
    payload["requirements"] = retained
    _combine_simple_choices(payload)
    _deduplicate(payload)
    reviews = []
    for item in payload.get("review_requirements", []):
        traces = _traces(item, lines, patterns)
        if traces:
            item.update(source_section=traces[0]["source_section"], source_quote=traces[0]["source_quote"], source_quotes=traces)
            if item.get("priority") not in {"required", "preferred"} or traces[0]["source_section"] == "preferred":
                item["priority"] = traces[0]["source_section"]
            reviews.append(item)
        else:
            source.setdefault("excluded_reviews", []).append(item)
            diagnostic(payload, "UNSUPPORTED_REVIEW_SOURCE", "A reference item has no candidate-source evidence and was excluded.", requirement_id=item.get("id"))
    payload["review_requirements"] = reviews
    for item in payload.get("uncertain_fields", []):
        item.setdefault("path", "source")
        item.setdefault("reason_code", "EXTRACTION_NOTE")
        item.setdefault("note", "Source requires clarification.")
        item.setdefault("severity", "info")
    for reason in (source.get("scoring_readiness") or {}).get("reasons", []):
        if not any(item["reason_code"] == reason for item in payload["uncertain_fields"]):
            diagnostic(payload, reason, "The source contains an unresolved extraction condition.")
    if not payload["requirements"]:
        diagnostic(payload, "NO_SCOREABLE_REQUIREMENTS", "No source-grounded candidate requirements are available.", severity="blocking")
    blocked = any(item.get("severity") == "blocking" for item in payload["uncertain_fields"])
    source["scoring_readiness"] = {"status": "blocked" if blocked else "ready", "reasons": sorted({item["reason_code"] for item in payload["uncertain_fields"]})}


def is_publishable(jd: object) -> bool:
    if not isinstance(jd, dict) or jd.get("schema_version", 1) != 2:
        return True
    return bool(jd.get("requirements")) and not any(item.get("severity") == "blocking" for item in jd.get("uncertain_fields", []))
