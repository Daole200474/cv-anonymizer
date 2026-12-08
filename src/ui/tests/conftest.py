"""Shared offline helpers for UI tests (synthetic test data only)."""
from __future__ import annotations

import re
import uuid

from src.scoring.jd import validate_jd
from src.ui import app as ui


def synthetic_normalize_jd_text(
    raw_text: str,
    *,
    weights: dict[str, float] | None = None,
    fallback_title: str | None = None,
) -> dict[str, object]:
    """Deterministic offline JD parser for synthetic UI test fixtures."""
    lines = [line.strip() for line in str(raw_text or "").splitlines() if line.strip()]
    title = (fallback_title or "").strip()
    role: str | None = None
    requirements: list[dict[str, object]] = []

    def add_csv(criterion: str, value: str) -> None:
        for item in [part.strip() for part in value.split(",") if part.strip()]:
            if criterion == "languages":
                requirements.append({
                    "id": f"language-{len(requirements) + 1}",
                    "criterion": "languages",
                    "priority": "required",
                    "language": item,
                })
            else:
                requirements.append({
                    "id": f"{criterion}-{len(requirements) + 1}",
                    "criterion": criterion,
                    "priority": "required",
                    "name": item,
                })

    for line in lines:
        lower = line.lower()
        if lower.startswith("title:"):
            title = title or line.split(":", 1)[1].strip()
        elif lower.startswith("role:"):
            role = line.split(":", 1)[1].strip() or None
        elif lower.startswith("skills:"):
            add_csv("skills", line.split(":", 1)[1])
        elif lower.startswith("tools:"):
            add_csv("tools", line.split(":", 1)[1])
        elif lower.startswith("certifications:"):
            add_csv("certifications", line.split(":", 1)[1])
        elif lower.startswith("education:"):
            add_csv("education", line.split(":", 1)[1])
        elif lower.startswith("languages:"):
            add_csv("languages", line.split(":", 1)[1])
        elif lower.startswith("experience:"):
            match = re.search(r"(\d+(?:\.\d+)?)", line.split(":", 1)[1])
            if match:
                years = float(match.group(1))
                if years > 0:
                    requirements.append({
                        "id": f"experience-{len(requirements) + 1}",
                        "criterion": "experience",
                        "priority": "required",
                        "minimum_years": years,
                    })
        elif not title:
            title = line[:120]

    if not title:
        title = "Synthetic Job"

    return validate_jd({
        "jd_id": f"ui-test-{uuid.uuid4()}",
        "job_profile": {"title": title, "role": role, "target_level": None},
        "requirements": requirements,
        "responsibilities": [],
        "weights": weights or ui.equal_active_weights(requirements),
        "scoring_policy": {},
        "uncertain_fields": [],
        "source": {"type": "text", "parser": "synthetic-test", "confidence": 1.0},
    })
