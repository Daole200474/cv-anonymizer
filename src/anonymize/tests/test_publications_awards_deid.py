"""Synthetic tests verifying awards/publications remain visible while direct PII and personal profiles stay redacted."""

from __future__ import annotations

from pathlib import Path

import pymupdf

from cv_privacy_processor.pipeline import create_anonymized_pdf
from cv_privacy_processor.policy import Policy
from cv_privacy_processor.redaction import (
    SAFE_AWARD_LABEL,
    SAFE_PUBLICATION_PUBLISHED,
    SAFE_PUBLICATION_UNDER_REVIEW,
    flatten_pdf_with_safe_text_layer,
)


def test_two_column_pdf_preserves_publications_and_awards_while_sanitizing_pii_links_annots_and_xmp(tmp_path: Path):
    source = tmp_path / "two_col_cv.pdf"
    destination = tmp_path / "anon_cv.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    # Left column: Publications and Awards alongside personal profile link & email
    page.insert_text((40, 50), "Email: researcher@example.test", fontsize=9)
    page.insert_text((40, 65), "ORCID: https://orcid.org/0000-0001-2345-6789", fontsize=9)
    page.insert_link(
        {
            "kind": pymupdf.LINK_URI,
            "from": pymupdf.Rect(40, 56, 260, 70),
            "uri": "https://orcid.org/0000-0001-2345-6789",
        }
    )
    page.insert_text((40, 90), "PUBLICATIONS", fontsize=11)
    page.insert_text(
        (40, 110),
        "Novel Privacy Model.\n"
        "Published in IEEE Access, 2024.\n"
        "Second Manuscript Under Review at ICML 2025.",
        fontsize=9,
    )
    page.insert_text((40, 210), "HONORS & AWARDS", fontsize=11)
    page.insert_text(
        (40, 230),
        "- First Prize National Synthetic Contest 2024\n"
        "- Best Capstone Award 2023",
        fontsize=9,
    )
    # Right column: Skills and Experience remain intact
    page.insert_text((320, 80), "SKILLS", fontsize=11)
    page.insert_text((320, 100), "Python, FastAPI, PostgreSQL, Selenium", fontsize=9)
    page.insert_text((320, 160), "WORK EXPERIENCE", fontsize=11)
    page.insert_text(
        (320, 180),
        "QA Engineer\n"
        "01/2023 - Present\n"
        "- Published mobile app releases to Play Store.\n"
        "- Built automated API regression tests.",
        fontsize=9,
    )
    # Sticky-note annotation and XMP XML metadata carrying PII must still be stripped
    annot = page.add_text_annot((50, 95), "researcher@example.test note")
    annot.set_info(title="Researcher", subject="Private Note")
    annot.update()
    doc.set_metadata({"title": "Personal CV", "author": "researcher@example.test"})
    doc.set_xml_metadata(
        '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        "<rdf:Description><dc:creator>researcher@example.test</dc:creator></rdf:Description></rdf:RDF></x:xmpmeta>"
    )
    doc.save(source)
    doc.close()

    create_anonymized_pdf(source, destination, Policy(), tmp_path)
    assert destination.is_file()

    out = pymupdf.open(destination)
    try:
        out_page = out[0]
        extracted = out_page.get_text()
        # Direct PII & personal profile links are redacted
        assert "researcher@example.test" not in extracted
        assert "0000-0001-2345-6789" not in extracted
        assert out_page.get_links() == []
        assert list(out_page.annots() or []) == []
        assert out.metadata.get("title") == "Anonymized CV"
        assert "researcher@example.test" not in (out.get_xml_metadata() or "")
        # Award & publication titles remain visible for recruiter review
        assert "Novel Privacy Model" in extracted
        assert "Published in IEEE Access, 2024." in extracted
        assert "Second Manuscript Under Review at ICML 2025." in extracted
        assert "First Prize National Synthetic Contest 2024" in extracted
        assert "Best Capstone Award 2023" in extracted
        # Neighboring right column remains intact
        assert "Python, FastAPI, PostgreSQL, Selenium" in extracted
        assert "Published mobile app releases to Play Store" in extracted
        assert "Built automated API regression tests" in extracted
    finally:
        out.close()


def test_flatten_pdf_preserves_vietnamese_text_and_strips_xmp(tmp_path: Path):
    pdf_path = tmp_path / "flat.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 50), "Redacted visual content")
    doc.save(pdf_path)
    doc.close()

    safe_text = f"PUBLICATIONS\n{SAFE_PUBLICATION_PUBLISHED}\n{SAFE_PUBLICATION_UNDER_REVIEW}\nAWARDS\n{SAFE_AWARD_LABEL}"
    flatten_pdf_with_safe_text_layer(pdf_path, safe_text)

    out = pymupdf.open(pdf_path)
    try:
        text = out[0].get_text()
        assert SAFE_PUBLICATION_PUBLISHED in text
        assert SAFE_PUBLICATION_UNDER_REVIEW in text
        assert SAFE_AWARD_LABEL in text
        assert (out.get_xml_metadata() or "") == ""
    finally:
        out.close()


def test_academic_cv_preserves_publications_awards_and_scholarships_while_keeping_adjacent_sections(tmp_path: Path):
    """Academic CV keeps awards, scholarships, and conference papers visible while preserving core sections."""
    source = tmp_path / "academic_cv.pdf"
    destination = tmp_path / "academic_anon.pdf"
    doc = pymupdf.open()
    page1 = doc.new_page(width=595, height=842)
    page1.insert_text(
        (50, 50),
        "Email: candidate.academic@example.test\n"
        "Phone: 0912345678\n"
        "\n"
        "Education\n"
        "Bachelor's Program in Computer Science\n"
        "Cumulative GPA: 3.26 / 4.00\n"
        "Academic Scholarships:\n"
        "- Semester 1, Academic Year 2025-2026 (Semester GPA: 3.79 / 4.00).\n"
        "\n"
        "Work Experience\n"
        "IT Staff\n"
        "Aug 2024 - Apr 2026\n"
        "- Maintained IT operations and supported core software systems.\n"
        "\n"
        "Publications & Research Awards\n"
        "[1] An Event-Driven Edge AI System for Multi-Camera Surveillance 2026\n"
        "- The 3rd International Conference on Synthetic Tech (SYNTHCONF 2026).\n"
        "- Best Oral Presentation Award - Track A, SYNTHCONF 2026.\n"
        "\n"
        "Technical Skills\n"
        "Programming Languages: Python, Java, C/C++\n",
        fontsize=9,
    )
    page2 = doc.new_page(width=595, height=842)
    page2.insert_text(
        (50, 50),
        "Additional Research Achievements\n"
        "- Promising Award - Student Scientific Research Conference 2025, Volume II.\n"
        "\n"
        "Research Interests\n"
        "Edge Artificial Intelligence, Computer Vision, Deep Learning.\n",
        fontsize=9,
    )
    doc.save(source)
    doc.close()

    create_anonymized_pdf(source, destination, Policy(), tmp_path)
    out = pymupdf.open(destination)
    try:
        full_text = "\n".join(p.get_text() for p in out)
        # Direct contact PII is redacted
        assert "candidate.academic@example.test" not in full_text
        assert "0912345678" not in full_text
        # Publications, awards, scholarships, and adjacent sections remain visible
        assert "An Event-Driven Edge AI System for Multi-Camera Surveillance 2026" in full_text
        assert "Best Oral Presentation Award" in full_text
        assert "Promising Award - Student Scientific Research Conference 2025" in full_text
        assert "Bachelor's Program in Computer Science" in full_text
        assert "Cumulative GPA: 3.26 / 4.00" in full_text
        assert "Maintained IT operations" in full_text
        assert "Python, Java, C/C++" in full_text
    finally:
        out.close()
