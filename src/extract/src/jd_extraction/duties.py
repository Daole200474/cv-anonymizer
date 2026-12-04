"""Recover explicit duty technologies and merge them with candidate qualifications.

Gemini handles open vocabulary. This small literal fallback also protects common
stack details when a provider omits them; it never reads benefits or job titles.
"""
from __future__ import annotations

import re


_TERMS = (
    ("tools", "Go", r"golang|(?-i:Go)"),
    ("tools", "Fiber", r"fiber(?:\s+v\d+)?"),
    ("tools", "sqlx", r"sqlx"),
    ("tools", "PostgreSQL", r"postgres(?:ql)?"),
    ("tools", "MySQL", r"mysql"),
    ("tools", "SQL Server", r"(?:microsoft\s+)?sql\s+server|mssql"),
    ("tools", "Redis", r"redis"),
    ("tools", "MongoDB", r"mongodb"),
    ("tools", "RabbitMQ", r"rabbitmq"),
    ("tools", "Kafka", r"(?:apache\s+)?kafka"),
    ("tools", "Docker", r"docker"),
    ("tools", "Kubernetes", r"kubernetes|k8s"),
    ("tools", "Linux", r"linux"),
    ("tools", "Git", r"git"),
    ("tools", "GitHub", r"github(?!\s+copilot)"),
    ("tools", "NestJS", r"nestjs"),
    ("tools", "Flutter", r"flutter"),
    ("tools", "Postman", r"postman"),
    ("tools", "Jira", r"jira"),
    ("tools", "Azure DevOps", r"azure\s+devops"),
    ("tools", "Figma", r"figma"),
    ("tools", "ChatGPT", r"chatgpt"),
    ("tools", "GitHub Copilot", r"github\s+copilot"),
    ("tools", "Cursor", r"cursor"),
    ("tools", "Claude", r"claude"),
    ("tools", "Gemini", r"gemini"),
    ("tools", "AI Programming Assistant", r"công\s+cụ\s+ai\s+(?:hỗ\s+trợ\s+)?lập\s+trình|ai[- ]assisted\s+coding|ai\s+coding(?:\s+tools?)?"),
    ("skills", "Microservices", r"microservices?"),
    ("skills", "Clean Architecture", r"clean\s+architecture"),
    ("skills", "Clean Code", r"clean\s+code"),
    ("skills", "RESTful API", r"rest(?:ful)?\s+apis?"),
    ("skills", "WebSocket", r"websockets?"),
    ("skills", "MQTT", r"mqtt"),
    ("skills", "RTSP", r"rtsp"),
    ("skills", "ONVIF", r"onvif"),
    ("skills", "SQL Querying", r"(?:viết|write|writing)\s+(?:câu\s+)?(?:truy\s+vấn\s+sql|sql\s+quer(?:ies|y))"),
    ("skills", "Query Optimization", r"tối\s+ưu\s+(?:hóa\s+)?truy\s+vấn|optimiz\w*\s+(?:sql\s+)?quer(?:ies|y)"),
    ("skills", "Functional Testing", r"functional\s+testing|kiểm\s+thử\s+chức\s+năng"),
    ("skills", "Integration Testing", r"integration\s+testing|kiểm\s+thử\s+tích\s+hợp"),
    ("skills", "Regression Testing", r"regression\s+testing|kiểm\s+thử\s+hồi\s+quy"),
    ("skills", "API Testing", r"api\s+testing|kiểm\s+thử\s+api"),
    ("skills", "Test Case Design", r"test\s+cases?"),
    ("skills", "Test Planning", r"test\s+plans?"),
    ("skills", "Test Automation", r"automation\s+test(?:ing)?|kiểm\s+thử\s+tự\s+động"),
)


def _key(value: object) -> str:
    text = " ".join(str(value or "").casefold().split())
    return {"golang": "go", "postgres": "postgresql", "rest api": "restful api"}.get(text, text)


def merge_duty_requirements(payload: dict, candidates: list[dict]) -> None:
    """Explicit qualification priorities/choices win over overlapping duty terms."""
    rows = payload.setdefault("requirements", [])
    represented = {_key(value) for row in rows if row.get("criterion") in {"skills", "tools"}
                   for value in [row.get("name"), row.get("canonical_name"), *(row.get("alternatives") or [])]
                   if value}
    for candidate in candidates:
        if candidate.get("criterion") not in {"skills", "tools"}:
            continue
        values = candidate.get("alternatives") or [candidate.get("canonical_name") or candidate.get("name")]
        keys = {_key(value) for value in values if value}
        if not keys or keys <= represented:
            continue
        # Do not make an existing explicit OR choice mandatory through a duty.
        if candidate.get("alternatives") and keys & represented:
            continue
        row = {**candidate, "id": f"duty-technical-{len(rows) + 1}"}
        rows.append(row)
        represented |= keys
        payload.setdefault("source", {}).setdefault("requirement_origins", {})[row["id"]] = "responsibilities"


def recover_duty_technologies(payload: dict, duties: list[str]) -> None:
    """Extract only literal technical concepts, never general task sentences."""
    candidates = []
    for duty in duties:
        for clause in re.split(r"[;\n]|\bbut\b|\bnhưng\b", duty, flags=re.IGNORECASE):
            if re.search(r"\b(?:not|never|without)\b|\bkhông\b|\bchưa\b", clause, re.IGNORECASE):
                continue
            priority = "preferred" if re.search(r"ưu\s+tiên|lợi\s+thế|preferred|optional", clause, re.IGNORECASE) else "required"
            terms = [(criterion, name) for criterion, name, pattern in _TERMS
                     if re.search(rf"(?<!\w)(?:{pattern})(?!\w)", clause, re.IGNORECASE)]
            # Honor an explicit alternative list instead of recovering its members as AND.
            if len(terms) > 1 and re.search(r"\b(?:or|hoặc)\b", clause, re.IGNORECASE):
                # The model preserves mixed/compound clauses; fallback stays conservative.
                if (len({criterion for criterion, _ in terms}) == 1
                        and not re.search(r"\b(?:and|và)\b", clause, re.IGNORECASE)):
                    candidates.append({"criterion": terms[0][0], "priority": priority,
                                       "name": " or ".join(name for _, name in terms),
                                       "alternatives": [name for _, name in terms], "minimum_matches": 1,
                                       "source_quote": duty})
                continue
            for criterion, name in terms:
                candidates.append({"criterion": criterion, "priority": priority, "name": name,
                                   "canonical_name": name, "source_quote": duty})
    merge_duty_requirements(payload, candidates)
