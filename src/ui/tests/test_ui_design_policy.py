from __future__ import annotations

import re
from pathlib import Path


UI_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_FILES = [
    *sorted((UI_ROOT / "templates").rglob("*.html")),
    *sorted((UI_ROOT / "static").rglob("*.css")),
    *sorted((UI_ROOT / "static").rglob("*.js")),
    *sorted((UI_ROOT / "static" / "locales").glob("*.json")),
]
FORBIDDEN_ARROWS = re.compile(r"[←-↙↔↕↖↗↘↺↻➔➜➝➞➟➠➡]", re.UNICODE)
EMOJI = re.compile(r"[\U0001F000-\U0001FAFF]", re.UNICODE)


def test_recruiter_ui_has_no_decorative_icons_emojis_or_arrows():
    """Preserve the clean academic UI policy declared in AGENTS.md."""
    violations: list[str] = []
    for path in FRONTEND_FILES:
        content = path.read_text(encoding="utf-8")
        if FORBIDDEN_ARROWS.search(content) or EMOJI.search(content):
            violations.append(str(path.relative_to(UI_ROOT)))
    assert not violations, f"Forbidden icon, emoji, or arrow characters: {', '.join(violations)}"


def test_evaluation_lab_escapes_dynamic_assessment_text_before_html_rendering():
    """Model responses and imported JSON are untrusted browser input."""
    content = (UI_ROOT / "templates" / "evaluation_lab.html").read_text(encoding="utf-8")
    for safe_render in (
        "escapeHtml(item.error",
        "escapeHtml((asm.candidate_level || {}).rationale",
        "escapeHtml(asm.summary_comment)",
        "escapeHtml(e)",
        "escapeHtml(g)",
        "escapeHtml(q)",
    ):
        assert safe_render in content
