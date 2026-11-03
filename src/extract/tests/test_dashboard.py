from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"


def test_dashboard_assets_are_present_and_configurable():
    html = (UI / "candidate-dashboard.html").read_text(encoding="utf-8")
    ranking = (UI / "ranking-dashboard.html").read_text(encoding="utf-8")
    profiles = json.loads((UI / "role_profiles.json").read_text(encoding="utf-8"))

    assert "type=\"file\" accept=\".json,application/json\"" in html
    assert "jdFile" in html and "roleFile" in html
    assert "uncertain_fields" in html
    assert "JD fit & vị trí phù hợp" in html
    assert "normalized JD JSON" in ranking
    assert "multiple" in ranking
    assert len(profiles["roles"]) >= 5
    assert all({"id", "label", "keywords", "skills", "tools"} <= set(role) for role in profiles["roles"])


def test_dashboard_is_offline_and_escapes_rendered_values():
    html = (UI / "candidate-dashboard.html").read_text(encoding="utf-8")

    assert "fetch(" not in html
    assert "XMLHttpRequest" not in html
    assert "const esc =" in html
    assert "jdText" in html


def test_sample_schema_has_required_dashboard_sections():
    sample = json.loads((ROOT / "extracted_cv_sample.json").read_text(encoding="utf-8"))

    for key in ("document_id", "candidate_profile", "education", "skills", "work_experience", "uncertain_fields"):
        assert key in sample
