from __future__ import annotations

import json
from pathlib import Path

from src.extract.schema import normalize_payload, validate_payload
from src.scoring.rubric import score_cv


def test_schema_normalization_and_validation():
    payload = normalize_payload({"extracted_at": "2026-10-29T00:00:00Z", "skills": {}}, document_id="00000000-0000-4000-8000-000000000001")
    assert payload["schema_version"] == "1.0"
    assert "extracted_at" not in payload
    assert not validate_payload(payload)


def test_scoring_is_deterministic_and_evidence_based():
    cv = {"document_id": "cv-1", "skills": {"technical_skills": ["Python"], "tools": ["Jira"], "domain_knowledge": []}, "education": [{"degree": "Bachelor"}], "work_experience": [], "candidate_profile": {"total_years_experience": {"value": 0}}}
    jd = {"required_skills": ["Python"], "preferred_skills": ["Jira"], "weights": {"required_skills": 0.6, "preferred_skills": 0.2, "experience": 0.1, "education": 0.1}}
    first = score_cv(cv, jd)
    second = score_cv(cv, jd)
    assert first == second
    assert "required skill: python" in first["evidence"]
