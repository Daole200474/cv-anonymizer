from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.scoring.jd import DEFAULT_WEIGHTS, JDValidationError, MockJDParser, normalize_jd_text, validate_jd
from src.scoring.report import build_ranking_html
from src.scoring.rubric import score_cv, score_directory


def jd() -> dict:
    return {
        "jd_id": "synthetic-qa-001", "title": "QA Engineer", "role": "Manual Tester",
        "must_have": {"skills": ["API testing"], "tools": ["Postman"], "min_years_experience": 2, "projects": [], "education": [], "certifications": [], "languages": []},
        "nice_to_have": {"skills": ["Regression testing"], "tools": ["Jira"], "min_years_experience": None, "projects": [], "education": [], "certifications": [], "languages": []},
        "weights": DEFAULT_WEIGHTS, "uncertain_fields": [], "source": {"type": "json", "parser": "manual", "confidence": 1.0},
    }


def cv() -> dict:
    return {
        "document_id": "candidate-001",
        "candidate_profile": {"total_years_experience": {"value": 3, "confidence": 0.9}},
        "skills": {"technical_skills": ["API testing", "Regression testing"], "tools": ["Postman", "Jira"]},
        "work_experience": [{"role": "Manual Tester", "responsibilities": ["API testing"]}],
        "education": [], "certifications": [], "uncertain_fields": [],
    }


def test_jd_validation_requires_weights_sum_to_one():
    payload = jd()
    payload["weights"] = {**DEFAULT_WEIGHTS, "skills": 0.2}
    with pytest.raises(JDValidationError):
        validate_jd(payload)


def test_txt_parser_normalizes_mock_payload_and_overrides_weights():
    parsed = normalize_jd_text("Need a tester", parser=MockJDParser(jd()), weights=DEFAULT_WEIGHTS)
    assert parsed["jd_id"] == "synthetic-qa-001"
    assert parsed["source"]["parser"] == "mock"


def test_txt_parser_uses_default_weights_when_not_overridden():
    parsed = normalize_jd_text("Need a tester", parser=MockJDParser(jd()))
    assert parsed["weights"] == DEFAULT_WEIGHTS
    assert parsed["source"]["weights_source"] == "default"


def test_txt_parser_accepts_string_source_metadata():
    class StringSourceParser:
        def parse(self, text):
            value = jd()
            value["source"] = "synthetic fixture"
            return value

    parsed = normalize_jd_text("Need a tester", parser=StringSourceParser())
    assert parsed["source"]["note"] == "synthetic fixture"


def test_score_is_deterministic_and_contains_evidence():
    first = score_cv(cv(), jd())
    second = score_cv(cv(), jd())
    assert first == second
    assert first["score"] > 0
    assert "skills: api testing" in first["evidence"]
    assert "skills: api testing" in first["comment"]["strengths"]


def test_directory_skips_manifest_and_writes_safe_html(tmp_path: Path):
    (tmp_path / "candidate.json").write_text(json.dumps(cv()), encoding="utf-8")
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    results = score_directory(tmp_path, jd())
    assert len(results) == 1
    html = build_ranking_html(results, jd())
    assert "candidate-001" in html
    assert "<script" not in html.lower()


def test_unspecified_jd_criteria_are_not_scored_or_awarded_full_points():
    payload = jd()
    payload["must_have"]["tools"] = []
    payload["nice_to_have"]["tools"] = []
    payload["must_have"]["education"] = []
    payload["must_have"]["certifications"] = []
    payload["must_have"]["languages"] = []
    result = score_cv(cv(), payload)
    assert result["criteria"]["tools"]["score"] is None
    assert result["criteria"]["tools"]["status"] == "not_specified"
    assert "tools" not in result["active_criteria"]
    assert result["active_weight"] < 1.0
    assert abs(sum(result["effective_weights"].values()) - 1.0) < 1e-5
