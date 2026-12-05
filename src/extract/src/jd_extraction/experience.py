"""Recover simple explicit month/year ranges without inventing seniority."""
import re

_EXPERIENCE_WORDING = (
    r"(?:(?:kinh\s+nghiệm(?:\s+làm\s+việc)?|làm\s+việc)"
    r"(?:\s+thực\s+tế)?|experience)"
)
_RANGE = re.compile(
    r"(?<!\w)(?:từ\s+|from\s+)?(?P<low>\d+(?:[.,]\d+)?)\s*"
    r"(?P<low_unit>tháng|months?|năm|years?)?\s*(?:đến|to|[-–])\s*"
    r"(?P<high>\d+(?:[.,]\d+)?)\s*(?P<high_unit>tháng|months?|năm|years?)\s*"
    rf"(?:of\s+)?{_EXPERIENCE_WORDING}\b(?P<role>[^.;\n]*)", re.IGNORECASE,
)
_MINIMUM = re.compile(
    r"(?<![\w.,])(?P<low>\d+(?:[.,]\d+)?)\s*\+?\s*"
    r"(?P<unit>tháng|months?|năm|years?)\s*"
    rf"(?:of\s+)?{_EXPERIENCE_WORDING}\b(?P<role>[^.;,\n]*)", re.IGNORECASE,
)


def _key(text: str) -> str:
    return " ".join(str(text).strip(" -*•\t.").casefold().split())


def repair_duration_ranges(payload: dict, lines: list[tuple[str, str]]) -> None:
    requirements = payload.setdefault("requirements", [])
    reviews = payload.setdefault("review_requirements", [])
    for priority, source in lines:
        ranged = bool(_RANGE.search(source))
        matches = list((_RANGE if ranged else _MINIMUM).finditer(source))
        if len(matches) != 1 or re.search(r"cam kết|commitment|availability|thời gian thực tập", source, re.IGNORECASE):
            continue
        if not ranged and re.search(r"tối đa|không quá|dưới|at most|up to|less than|no more than|không (?:cần|yêu cầu)", source, re.IGNORECASE):
            continue  # A maximum or waived duration is not a minimum requirement.
        fresher_accepted = bool(re.search(
            r"\bfreshers?\b.{0,160}(?:vẫn\s+được\s+xem\s+xét|được\s+cân\s+nhắc|(?:also\s+)?considered|accepted|welcome)",
            source, re.IGNORECASE))
        match = matches[0]
        role = re.split(r"\b(?:trong đó|including|of which)\b", match["role"], maxsplit=1, flags=re.IGNORECASE)[0]
        role = re.sub(r"^(?:in|as|trong|ở|với|vị trí)\s+", "", role.strip(), flags=re.IGNORECASE)
        if len(role.split()) > 8 or re.search(r"\b(?:or|hoặc|and|và)\b|,|\[", role, re.IGNORECASE):
            continue  # Compound alternatives or hidden domains need model/reviewer resolution.
        low = float(match["low"].replace(",", "."))
        high = float(match["high"].replace(",", ".")) if ranged else None
        low_unit = (match["low_unit"] or match["high_unit"]) if ranged else match["unit"]
        if low_unit.casefold().startswith(("tháng", "month")):
            low /= 12
        if ranged and match["high_unit"].casefold().startswith(("tháng", "month")):
            high /= 12
        if high is not None and low > high:
            payload.setdefault("uncertain_fields", []).append({"path":"requirements",
                "reason_code":"AMBIGUOUS_EXPERIENCE_RANGE", "note":"The explicit experience range has reversed bounds."})
            continue
        attached = [r for r in requirements if r.get("criterion") == "experience"
                    and _key(r.get("source_quote") or "") == _key(source)]
        if len(attached) > 1:
            continue
        if attached:
            row = attached[0]
        else:
            row = {"id":f"source-duration-{len(requirements)+1}"}
            requirements.append(row)
        row.update(criterion="experience", priority=priority, name=f"{role} Experience" if role else "Work Experience",
                   canonical_name=f"{role} Experience" if role else "Work Experience", minimum_years=round(low, 8),
                   experience_scope="evidence_scoped" if role else "overall", domain=role or None,
                   alternatives=[], minimum_matches=None, source_quote=source)
        reviews[:] = [r for r in reviews if not (
            _key(r.get("source_quote") or "") == _key(source)
            and r.get("category") == "qualitative_experience"
            and ((_RANGE if ranged else _MINIMUM).search(str(r.get("text") or ""))
                 or (role and _key(role) in _key(r.get("text") or ""))
                 or _key(r.get("text") or "") == _key(source)))]
        payload.setdefault("source", {}).setdefault("experience_ranges" if ranged else "experience_minimums", []).append({
            "requirement_id":row["id"], "minimum_years":round(low, 8), "maximum_years":round(high, 8) if high is not None else None,
            "note":"The explicit lower bound is scored; any source upper bound is retained as context.",
        })
        if fresher_accepted:
            payload["source"]["fresher_accepted"] = True
            payload["source"]["fresher_condition"] = source.strip(" -*•")
