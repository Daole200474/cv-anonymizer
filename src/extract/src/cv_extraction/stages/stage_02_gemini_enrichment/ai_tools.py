"""Preserve literal AI-tool evidence omitted by model enrichment.

This fallback uses anonymized CV text only. It does not turn AI/ML knowledge,
an editor, an aspiration or a negated statement into AI-tool experience.
"""
from __future__ import annotations

import re


_TOOLS = (
    ("GitHub Copilot", r"github\s*copilot"),
    ("Microsoft Copilot", r"microsoft\s+copilot"),
    ("ChatGPT", r"chat\s*gpt"),
    ("Claude Code", r"claude\s+code"),
    ("Claude", r"claude(?!\s+code)"),
    ("Gemini", r"(?:google\s+)?gemini"),
    ("Cursor", r"cursor(?:\s+(?:ai|ide))?"),
    ("Windsurf", r"windsurf"),
    ("Tabnine", r"tabnine"),
    ("Codeium", r"codeium"),
    ("Amazon Q Developer", r"amazon\s+q\s+developer"),
)
_UNSUPPORTED = re.compile(
    r"\b(?:not|never|without|haven't|hasn't|no\s+(?:experience|knowledge))\b|"
    r"không|chưa|dự\s+định|muốn\s+(?:học|tìm\s+hiểu)|"
    r"\b(?:plan\s+to|want\s+to|will\s+learn|would\s+like\s+to)\b", re.IGNORECASE,
)
_USE = re.compile(r"sử\s+dụng|biết\s+dùng|ứng\s+dụng|thành\s+thạo|dùng|"
                  r"viết|sinh\s+mã|\b(?:use[ds]?|using|proficient|familiar|applied|leveraged|wrote|generated|debugged)\b", re.IGNORECASE)
_AI = re.compile(r"\bai\b|artificial\s+intelligence|trí\s+tuệ\s+nhân\s+tạo", re.IGNORECASE)
_AI_TOOLS = re.compile(r"công\s+cụ\s+ai|\bai[- ]+(?:tools?|assistants?)\b", re.IGNORECASE)
_CODING = re.compile(r"lập\s+trình|viết\s+(?:code|mã)|sinh\s+(?:code|mã)|"
                     r"\b(?:coding|code|debugging|debug)\b", re.IGNORECASE)


def recover_ai_tools(payload: dict, source_text: str, deterministic_evidence: dict | None = None) -> dict:
    """Add source-backed tool names and explicit AI usage/coding capabilities."""
    skills = payload.setdefault("skills", {})
    tools = skills.setdefault("tools", [])
    technical = skills.setdefault("technical_skills", [])
    represented = {str(row.get("canonical_name") or row.get("name") or "").casefold()
                   for rows in (tools, technical) for row in rows}
    evidence_lines = (deterministic_evidence or {}).get("evidence_lines") or []

    def add(rows: list, name: str, clause: str) -> None:
        if name.casefold() not in represented:
            source_clause = " ".join(clause.casefold().split())
            evidence_ids = [str(line["id"]) for line in evidence_lines if line.get("id")
                            and str(line.get("text") or "").strip()
                            and (" ".join(str(line["text"]).casefold().split()) in source_clause
                                 or source_clause in " ".join(str(line["text"]).casefold().split()))]
            rows.append({"name": name, "canonical_name": name, "evidence_ids": evidence_ids})
            represented.add(name.casefold())

    for clause in re.split(r"[;\n]|\bbut\b|\bnhưng\b", source_text, flags=re.IGNORECASE):
        if _UNSUPPORTED.search(clause):
            continue
        named = []
        for name, pattern in _TOOLS:
            if not re.search(rf"(?<!\w)(?:{pattern})(?!\w)", clause, re.IGNORECASE):
                continue
            if name == "Cursor" and not (_AI.search(clause) or (_CODING.search(clause) and _USE.search(clause))
                                         or re.search(r"cursor\s+(?:ai|ide)", clause, re.IGNORECASE)):
                continue  # a database cursor is not an AI assistant
            add(tools, name, clause)
            named.append(name)
        if _USE.search(clause) and _AI_TOOLS.search(clause):
            add(tools, "AI Tools", clause)
        if _USE.search(clause) and _CODING.search(clause) and (named or _AI.search(clause)):
            add(technical, "AI-assisted Coding", clause)
    return payload
