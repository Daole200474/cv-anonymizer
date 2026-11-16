from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from jd_extraction.parser import DEFAULT_WEIGHTS, JDValidationError, MockJDParser, normalize_jd_text, validate_jd


def jd() -> dict:
    return {
        "jd_id": "synthetic-jd",
        "job_profile": {"title": "QA Engineer", "role": "Manual Tester", "target_level": "L1_JUNIOR"},
        "requirements": [
            {"id": "skill-1", "criterion": "skills", "priority": "required", "name": "API Testing"},
            {"id": "language-1", "criterion": "languages", "priority": "preferred", "language": "English", "minimum_cefr": "B2"},
            {"id": "language-2", "criterion": "languages", "priority": "preferred", "language": "Japanese", "minimum_cefr": "N3"},
            {"id": "experience-1", "criterion": "experience", "priority": "required", "minimum_years": 2},
        ],
        "responsibilities": [], "weights": DEFAULT_WEIGHTS, "scoring_policy": {},
        "uncertain_fields": [], "source": {"type": "synthetic", "parser": "manual", "confidence": 1.0},
    }


def test_jd_contract_preserves_multiple_language_requirements():
    normalized = validate_jd(jd())
    languages = [item for item in normalized["requirements"] if item["criterion"] == "languages"]
    assert [(item["language"], item["minimum_cefr"]) for item in languages] == [("English", "B2"), ("Japanese", "N3")]
    assert "schema_version" not in normalized


def test_jd_contract_rejects_legacy_groups():
    payload = jd()
    payload["must_have"] = {"skills": ["API Testing"]}
    with pytest.raises(JDValidationError, match="unexpected_top_level"):
        validate_jd(payload)


def test_text_parser_normalizes_canonical_mock_payload():
    normalized = normalize_jd_text("Need a tester", parser=MockJDParser(jd()))
    assert normalized["source"]["parser"] == "mock"
    assert normalized["job_profile"]["title"] == "QA Engineer"


def test_canonical_requirement_shape_validates():
    assert validate_jd(jd())["requirements"]
