from __future__ import annotations

import json
from pathlib import Path
import sys

import pymupdf
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from cv_extraction.extractor import SectionClassifier, extract_blocks, extract_document
from cv_extraction.schema import normalize_payload, preserve_placeholders, validate_payload
from cv_extraction.llm_enricher import _merge_evidence
from check_extraction import check_directory


def test_extract_document_matches_sample_contract(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text(
        (60, 70),
        "Software Tester\n"
        "SUMMARY\n"
        "Experienced tester with API testing and SQL.\n"
        "EDUCATION\n"
        "Bachelor of Information Technology\n"
        "GPA: 3.3/4.0\n"
        "SKILLS\n"
        "Postman, Jira, SQL, Manual Testing\n"
        "PROJECTS\n"
        "Library Website\n"
        "Role: Tester",
    )
    document.save(source)
    document.close()

    result = extract_document(source, SectionClassifier(None))
    assert set(result) == {
        "document_id", "extracted_at", "candidate_profile", "skills", "work_experience",
        "personal_projects", "education", "certifications", "awards", "activities",
    }
    assert result["document_id"] == source.stem
    assert result["candidate_profile"]["summary"]
    assert result["skills"]["technical_skills"] or result["skills"]["tools_and_frameworks"]
    assert result["personal_projects"]
    assert result["education"][0]["gpa"] == {"value": 3.3, "scale": 4.0}
    assert result["education"][0]["degree"] == "Bachelor"


def test_markdown_reader_can_be_selected(monkeypatch, tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    source.write_bytes(b"not parsed by the fake reader")
    monkeypatch.setattr(
        "cv_extraction.extractor._extract_blocks_docling",
        lambda _path: ["EDUCATION", "[SCHOOL]", "GPA: 3.3/4.0"],
    )
    assert extract_blocks(source, reader="docling") == ["EDUCATION", "[SCHOOL]", "GPA: 3.3/4.0"]


def test_normalize_payload_repairs_common_llm_shape_errors():
    payload = {
        "document_id": "candidate-1",
        "extracted_at": "2026-11-04T00:00:00Z",
        "candidate_profile": {"target_role": "QA Engineer", "total_years_experience": 3},
        "skills": {"tools_and_frameworks": ["Postman"]},
        "work_experience": [{"company": "[ORGANIZATION]", "start_date": "2023", "end_date": "Present", "is_current": True}],
        "education": [{"institution": "[SCHOOL]", "gpa": 3.3, "start_year": 2020, "end_year": 2024}],
    }
    normalized = normalize_payload(payload, document_id="candidate-1")
    normalized = preserve_placeholders(normalized, "[SCHOOL] [ORGANIZATION]")
    assert normalized["schema_version"] == "1.0"
    assert normalized["candidate_profile"]["target_role"]["value"] == "QA Engineer"
    assert normalized["skills"]["tools"] == ["Postman"]
    assert normalized["work_experience"][0]["end_date"] is None
    assert normalized["education"][0]["gpa"] == {"value": 3.3, "scale": None}
    assert validate_payload(normalized, "[SCHOOL] [ORGANIZATION]") == []


def test_llm_merge_does_not_erase_baseline_evidence_with_empty_values():
    merged = _merge_evidence(
        {"skills": {"technical_skills": ["API testing"]}, "work_experience": [{"role": "Tester"}]},
        {"skills": {"technical_skills": [], "tools": ["Postman"]}, "work_experience": []},
    )
    assert merged["skills"]["technical_skills"] == ["API testing"]
    assert merged["skills"]["tools"] == ["Postman"]
    assert merged["work_experience"] == [{"role": "Tester"}]


def test_normalize_payload_repairs_nested_cv_shapes():
    payload = {
        "candidate_profile": {"total_years_experience": "3 years"},
        "skills": {"tools_and_frameworks": "Postman", "languages": ["English"]},
        "work_experience": [{
            "start_date": "2022/1", "end_date": "Present",
            "projects": [{"project_name": "Booking API", "technology": "Postman"}],
        }],
        "education": [{"start_year": "2020", "end_year": "2024", "gpa": "3.3/4.0"}],
    }
    normalized = normalize_payload(payload, document_id="candidate-2")
    assert normalized["skills"]["tools"] == ["Postman"]
    assert normalized["skills"]["languages"][0]["language"] == "English"
    assert normalized["candidate_profile"]["total_years_experience"]["value"] == 3
    assert normalized["work_experience"][0]["start_date"] == "2022-01"
    assert normalized["work_experience"][0]["end_date"] is None
    assert normalized["work_experience"][0]["projects"][0]["name"] == "Booking API"
    assert normalized["education"][0]["gpa"] == {"value": 3.3, "scale": 4.0}


def test_normalize_payload_matches_scoring_sample_shapes():
    payload = {
        "candidate_profile": {"summary": "generated text", "target_role": "Manual Tester", "total_years_experience": 1.5},
        "contact": {"links": {"linkedin": "[PROFILE_URL]"}},
        "skills": {
            "technical_skills": ["Regression test"],
            "tools_and_frameworks": ["Jira Software", "Postman API", "JSON"],
            "languages": ["English"],
            "domain_knowledge": ["CRM"],
            "soft_skills": ["Communication"],
        },
        "work_experience": [{
            "responsibilities": ["Design test cases"],
            "start_date": "2025-03",
            "end_date": "Present",
            "is_current": True,
        }],
        "education": [{"institution": "[SCHOOL]"}],
        "certifications": [{"name": "ISTQB", "year": "2025"}],
        "awards": [{"title": "Award"}],
        "activities": [{"organization": "Club"}],
    }
    normalized = preserve_placeholders(
        normalize_payload(payload, document_id="candidate-3"),
        "[SCHOOL] [ADDRESS] [ORGANIZATION]",
    )
    assert "summary" not in normalized["candidate_profile"]
    assert "links" not in normalized["contact"]
    assert normalized["contact"]["location"] == "[ADDRESS]"
    assert normalized["skills"]["tools"] == ["Jira", "Postman"]
    assert "domain_knowledge" not in normalized["skills"]
    assert "soft_skills" not in normalized["skills"]
    assert "awards" not in normalized and "activities" not in normalized
    assert normalized["work_experience"][0]["responsibilities"] == [{"text": "Design test cases", "lang": ""}]
    assert normalized["work_experience"][0]["employment_type"] is None
    assert normalized["certifications"][0]["year"] == 2025
    assert validate_payload(normalized, "[SCHOOL] [ADDRESS] [ORGANIZATION]") == []


def test_check_directory_ignores_runtime_reports(tmp_path: Path):
    payload = normalize_payload({}, document_id="candidate-1")
    (tmp_path / "candidate-1.json").write_text(json.dumps(payload), encoding="utf-8")
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    (tmp_path / "qa-report-latest.json").write_text("{}", encoding="utf-8")
    report = check_directory(tmp_path)
    assert report["total"] == 1
    assert report["counts"]["FAIL"] == 0
