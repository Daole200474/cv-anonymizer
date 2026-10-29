from __future__ import annotations

from pathlib import Path
import sys

import pymupdf
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cv_extraction.extractor import SectionClassifier, extract_blocks, extract_document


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
