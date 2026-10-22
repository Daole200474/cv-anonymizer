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

PUBLIC_DOMAINS = {
    # Tech giants / Cloud / Platforms
    "google.com", "microsoft.com", "amazon.com", "apple.com", "meta.com",
    "aws.amazon.com", "azure.microsoft.com", "cloud.google.com", "firebase.google.com",
    "github.com", "gitlab.com", "bitbucket.org", "sourceforge.net",
    "docker.com", "kubernetes.io", "jenkins.io", "apache.org",
    # Programming languages & package registries
    "python.org", "pypi.org", "golang.org", "rust-lang.org",
    "nodejs.org", "npmjs.com", "oracle.com", "java.com",
    "php.net", "ruby-lang.org", "typescriptlang.org", "kotlinlang.org",
    "swift.org", "scala-lang.org", "dart.dev",
    # Frameworks & UI
    "react.dev", "reactjs.org", "vuejs.org", "angular.io", "angular.dev",
    "djangoproject.com", "flask.palletsprojects.com", "fastapi.tiangolo.com",
    "spring.io", "dotnet.microsoft.com", "flutter.dev",
    "getbootstrap.com", "tailwindcss.com", "mui.com",
    # Databases & infra
    "mongodb.com", "postgresql.org", "mysql.com", "redis.io", "elastic.co",
    "sqlite.org", "neo4j.com", "kafka.apache.org", "socket.io",
    # Productivity, Collaboration & Testing Tools
    "postman.com", "swagger.io", "atlassian.com", "jira.atlassian.com",
    "confluence.atlassian.com", "trello.com", "figma.com", "notion.so",
    "slack.com", "zoom.us", "selenium.dev", "cypress.io", "playwright.dev",
    # Education, Docs, References
    "w3schools.com", "geeksforgeeks.org", "stackoverflow.com",
    "medium.com", "wikipedia.org", "mozilla.org", "w3.org", "dev.to",
    "coursera.org", "udemy.com", "edx.org", "freecodecamp.org",
    "leetcode.com", "hackerrank.com", "codewars.com",
}


def is_public_domain(url_or_domain: str) -> bool:
    clean = re.sub(r"^(?:https?://)?(?:www\.)?", "", url_or_domain.strip().lower())
    host = clean.split("/")[0].split(":")[0]
    parts = host.split(".")
    for i in range(len(parts)):
        sub = ".".join(parts[i:])
        if sub in PUBLIC_DOMAINS:
            return True
    return False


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
