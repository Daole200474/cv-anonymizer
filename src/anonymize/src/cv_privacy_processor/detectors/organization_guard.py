from __future__ import annotations

import re

from ..models import Detection


# These are public, generic skills/tools and document types, not employers.
# The guard is deliberately narrow: it only suppresses an ORGANIZATION span
# when the span overlaps one of these complete terms. Genuine organisation
# detections outside this vocabulary remain redacted.
PUBLIC_TOOL_TERMS = (
    "API testing",
    "Confluence",
    "DBEaver",
    "GitHub",
    "GitLab",
    "Google Suite",
    "Google Workspace",
    "JIRA",
    "Microsoft Office",
    "Postman",
    "PowerPoint",
    "Selenium",
    "SQL Server",
    "SRS",
    "Swagger",
    "Test Plan",
    "Trello",
    "User Guide",
    "User-story",
    "User story",
    "Word",
    "Excel",
    # A common misspelling observed in CVs; treating it as a tool is safer
    # than producing unreadable partial redactions.
    "Confuence",
)


def _tool_ranges(text: str) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    for term in PUBLIC_TOOL_TERMS:
        pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", re.IGNORECASE)
        ranges.extend((match.start(), match.end()) for match in pattern.finditer(text))
    return ranges


def exclude_public_tool_false_positives(text: str, detections: list[Detection]) -> list[Detection]:
    """Keep known QA/Dev tool names when a NER model mislabels them as ORG.

    The NER output may be a fragment such as ``IR`` inside ``JIRA``. Overlap,
    rather than exact equality, is therefore required to avoid corrupting a
    skill list. Direct identifiers and non-tool organisation findings are not
    altered.
    """
    tools = _tool_ranges(text)
    return [
        item
        for item in detections
        if item.entity_type != "ORGANIZATION"
        or not any(item.start < end and item.end > start for start, end in tools)
    ]
