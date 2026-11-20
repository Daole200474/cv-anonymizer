from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from jd_extraction.parser import (
    DEFAULT_WEIGHTS,
    JDValidationError,
    MockJDParser,
    load_and_normalize,
    normalize_jd_text,
    validate_jd,
)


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


def test_jd_contract_defaults_and_validates_experience_scope():
    payload = jd()
    assert validate_jd(payload)["requirements"][3]["experience_scope"] == "overall"

    payload["requirements"][3]["experience_scope"] = "evidence_scoped"
    assert validate_jd(payload)["requirements"][3]["experience_scope"] == "evidence_scoped"

    payload["requirements"][3]["experience_scope"] = "invalid"
    with pytest.raises(JDValidationError, match="experience_scope"):
        validate_jd(payload)


def test_jd_contract_normalizes_common_llm_experience_scope_aliases():
    payload = jd()
    payload["requirements"][3]["experience_scope"] = "Total experience"
    assert validate_jd(payload)["requirements"][3]["experience_scope"] == "overall"

    payload["requirements"][3]["experience_scope"] = "relevant-experience"
    assert validate_jd(payload)["requirements"][3]["experience_scope"] == "evidence_scoped"


def test_jd_contract_rejects_legacy_groups():
    payload = jd()
    payload["must_have"] = {"skills": ["API Testing"]}
    with pytest.raises(JDValidationError, match="unexpected_top_level"):
        validate_jd(payload)


def test_text_parser_normalizes_canonical_mock_payload():
    normalized = normalize_jd_text("Need a tester", parser=MockJDParser(jd()))
    assert normalized["source"]["parser"] == "mock"
    assert normalized["job_profile"]["title"] == "QA Engineer"


def test_text_parser_omits_unquantified_llm_experience_without_blocking_jd():
    payload = jd()
    payload["requirements"].append({
        "id": "database-experience",
        "criterion": "experience",
        "priority": "required",
        "name": "Kinh nghiệm làm việc với cơ sở dữ liệu",
        "domain": "SQL, MySQL hoặc MongoDB",
    })

    with pytest.raises(JDValidationError, match="needs minimum_years"):
        validate_jd(payload)

    normalized = normalize_jd_text("Need database experience", parser=MockJDParser(payload))

    assert all(item["id"] != "database-experience" for item in normalized["requirements"])
    assert normalized["requirements"][-1]["id"] == "experience-1"
    assert normalized["uncertain_fields"][-1]["reason_code"] == "UNQUANTIFIED_EXPERIENCE_OMITTED"


def test_canonical_requirement_shape_validates():
    assert validate_jd(jd())["requirements"]


def test_filename_fallback_supplies_missing_llm_title(tmp_path: Path):
    payload = jd()
    payload["job_profile"] = {"role": "Tester", "target_level": None}
    source = tmp_path / "QUALITY-CONTROL.md"
    source.write_text("Role requirements", encoding="utf-8")

    normalized = load_and_normalize(source, parser=MockJDParser(payload))

    assert normalized["job_profile"]["title"] == "Quality Control"
    assert normalized["source"]["title_source"] == "filename_fallback"
    assert normalized["source"]["type"] == "md"
    assert normalized["uncertain_fields"][-1]["path"] == "job_profile.title"


def test_missing_title_without_safe_fallback_stays_blocked():
    payload = jd()
    payload["job_profile"] = {"role": "Tester", "target_level": None}

    with pytest.raises(JDValidationError, match="JD_LLM_OUTPUT_INVALID"):
        normalize_jd_text("Role requirements", parser=MockJDParser(payload))
