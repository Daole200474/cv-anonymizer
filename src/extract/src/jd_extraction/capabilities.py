"""Source-grounded capability normalization for deterministic CV scoring."""
from __future__ import annotations

import re
from typing import Any

_SQL_QUERY = re.compile(r"\bsql\b", re.IGNORECASE)
_QUERY_ACTION = re.compile(r"queries|query|querying|câu\s*lệnh|truy\s*vấn|tra\s*cứu", re.IGNORECASE)
_OPEN = re.compile(r"\be\.g\.|\bsuch\s+as\b|\blike\b|\bsimilar\b|\bother\b|\bequivalent\b|\betc\b|(?<!\w)như(?!\w)|tương\s*đương|\bv\.v\.?|\.\.\.|…", re.IGNORECASE)
_FAMILIES = (
    ("Programming Language", r"python|java(?:script)?|typescript|c#|c\+\+|scala|golang|\bgo\b|\bphp\b|ruby", r"programming language|ngôn\s*ngữ\s*lập\s*trình|languages"),
    ("Data Pipeline Tool", r"airflow|airbyte|\bdbt\b|n8n", r"pipeline|orchestrat"),
    ("Analytics Tool", r"firebase|google analytics|bigquery|adjust", r"analytics|phân\s*tích"),
    ("API Testing Tool", r"postman|insomnia|soap\s*ui", r"api|postman"),
    ("Relational Database", r"postgres(?:ql)?|mysql|sql\s*server|sqlite|oracle|mariadb", r"rdbms|relational|databases?|cơ\s*sở\s*dữ\s*liệu"),
    ("NoSQL Database", r"mongodb|cassandra|dynamodb|couchbase", r"nosql|document[- ]style"),
    ("Issue Tracking / Defect Management Tool", r"jira|linear|trello|gitlab\s*issues|redmine|testrail|youtrack", r"issue|defect|bug|quản\s*lý\s*lỗi|jira"),
    ("ML Framework", r"tensorflow|pytorch|jax|keras", r"framework|library|thư\s*viện"),
    ("Frontend Framework", r"react|vue|angular|svelte", r"framework|frontend|front-end"),
    ("Backend Framework", r"nestjs|express|fastapi|django|spring|laravel|flask", r"framework|backend|back-end"),
    ("Test Automation Framework", r"selenium|playwright|cypress|robot\s*framework", r"automation|testing\s*tools?|framework|kiểm\s*thử\s*tự\s*động"),
)


def _label(item: dict) -> str:
    return str(item.get("canonical_name") or item.get("name") or "").casefold().strip()


def normalize_capabilities(payload: dict[str, Any], lines: list[tuple[str, str]]) -> None:
    """An illustrative open family must not become a closed product requirement.

    SQL querying and database familiarity are separate capabilities. Source
    examples are retained as metadata and never counted as mandatory siblings.
    """
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    source = payload.setdefault("source", {})
    examples = source.setdefault("requirement_examples", {})
    for item in requirements:
        if not isinstance(item, dict) or item.get("criterion") not in {"skills", "tools"}:
            continue
        if item.get("criterion") == "skills" and _label(item) in {"sql", "sql querying", "sql query writing"}:
            quote = str(item.get("source_quote") or "")
            if re.search(r"\bsql\s*\(|sql[- ]style", quote, re.IGNORECASE) and not _QUERY_ACTION.search(quote):
                item.update(name="Relational Database", canonical_name="Relational Database", criterion="tools")
            else:
                item["name"] = item["canonical_name"] = "SQL Querying"
        quote = str(item.get("source_quote") or "")
        labels = " ".join([str(item.get("name") or ""), str(item.get("canonical_name") or ""),
                           *[str(x) for x in item.get("alternatives") or []],
                           *[str(x) for x in examples.get(str(item.get("id")), [])]])
        for family, members, context in _FAMILIES:
            if not re.search(members, labels, re.IGNORECASE):
                continue
            candidates = [(priority, line) for priority, line in lines
                          if (not quote or quote.replace("**", "").strip(" -*") in line.replace("**", ""))
                          and _OPEN.search(line) and re.search(context, line, re.IGNORECASE)
                          and re.search(members, line, re.IGNORECASE)]
            if not candidates:
                continue
            if item.get("alternatives"):
                examples.setdefault(str(item.get("id") or family), list(item["alternatives"]))
            item.update(name=family, canonical_name=family, criterion="skills" if family == "Programming Language" else "tools", alternatives=[], minimum_matches=None)
            break
    for priority, line in lines:
        if (re.search(r"trong\s+kiểm thử\s+api|for\s+api\s+testing", line, re.IGNORECASE)
                and not any(item.get("criterion") == "skills" and _label(item) == "api testing"
                            for item in requirements)):
            requirements.append({"id": f"source-api-{len(requirements)+1}", "criterion": "skills",
                                 "priority": priority, "name": "API Testing", "canonical_name": "API Testing",
                                 "source_quote": line})
        if not (_SQL_QUERY.search(line) and _QUERY_ACTION.search(line)):
            continue
        if any(isinstance(item, dict) and item.get("priority") == priority
               and item.get("criterion") == "skills" and _label(item) == "sql querying"
               for item in requirements):
            continue
        requirements.append({"id": f"source-sql-{len(requirements) + 1}",
                             "criterion": "skills", "priority": priority,
                             "name": "SQL Querying", "canonical_name": "SQL Querying",
                             "source_quote": line})
    # Collapse exact simple capabilities, not independent constraints or choices.
    seen = set()
    retained = []
    for item in requirements:
        if isinstance(item, dict) and item.get("criterion") in {"skills", "tools"} and not item.get("alternatives"):
            constraints = tuple(str(item.get(key)) for key in (
                "minimum_years", "minimum_matches", "domain", "minimum_score", "minimum_cefr"))
            signature = (item.get("criterion"), item.get("priority"), _label(item), constraints)
            if signature in seen:
                continue
            seen.add(signature)
        retained.append(item)
    payload["requirements"] = retained
