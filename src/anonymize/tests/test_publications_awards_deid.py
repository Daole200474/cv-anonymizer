"""Comprehensive synthetic tests for Publications and Awards de-identification."""

from __future__ import annotations

from pathlib import Path

import pymupdf

from cv_privacy_processor.detectors import AwardDetector, PublicationDetector
from cv_privacy_processor.pipeline import create_anonymized_pdf
from cv_privacy_processor.policy import Policy
from cv_privacy_processor.redaction import (
    SAFE_AWARD_LABEL,
    SAFE_PUBLICATION_PUBLISHED,
    SAFE_PUBLICATION_RESEARCH,
    SAFE_PUBLICATION_UNDER_REVIEW,
    flatten_pdf_with_safe_text_layer,
    redact,
)


def _redact_all(text: str) -> str:
    detections = PublicationDetector().detect(text) + AwardDetector().detect(text)
    redacted, _ = redact(text, detections, high_privacy=True)
    return redacted


def test_publication_three_status_labels_and_deduplication():
    text = (
        "CÔNG BỐ KHOA HỌC\n"
        "- A. Nguyen, B. Tran. \"Graph Retrieval for Screening\". Published in IEEE Access, Vol. 12, 2024.\n"
        "  DOI: https://doi.org/10.1109/ACCESS.2024.999999\n"
        "- A. Nguyen. \"Second Confirmed Article\". Accepted at ACL 2023.\n"
        "- A. Nguyen. \"Blind Hiring Fairness Framework\". Submitted to ACM FAccT 2025 (under review).\n"
        "- A. Nguyen. \"Bản thảo mô hình tối ưu\", đang gửi xét duyệt tại tạp chí quốc tế 2025.\n"
        "- A. Nguyen. \"Exploring Synthetic Data for Document Privacy\" (arXiv preprint, 2024).\n"
        "- Nghiên cứu phương pháp tách bố cục tài liệu đa cột.\n"
        "KỸ NĂNG\n"
        "Python, SQL, PyTorch"
    )
    redacted = _redact_all(text)
    for secret in (
        "Graph Retrieval",
        "Second Confirmed Article",
        "Blind Hiring Fairness Framework",
        "Bản thảo mô hình tối ưu",
        "Exploring Synthetic Data",
        "tách bố cục tài liệu",
        "IEEE Access",
        "ACL 2023",
        "ACM FAccT",
        "10.1109/ACCESS.2024.999999",
        "arXiv",
        "2024",
        "2023",
        "2025",
    ):
        assert secret not in redacted
    assert redacted.count(SAFE_PUBLICATION_PUBLISHED) == 1
    assert redacted.count(SAFE_PUBLICATION_UNDER_REVIEW) == 2
    assert "Có bản thảo đang xét duyệt về xử lý CV và tuyển dụng" in redacted
    assert "Có nghiên cứu khoa học về phân tích dữ liệu" in redacted
    assert "Có nghiên cứu khoa học về xử lý tài liệu và OCR" in redacted
    assert redacted.count(SAFE_PUBLICATION_RESEARCH) == 2
    assert "Python, SQL, PyTorch" in redacted


def test_empty_missing_and_placeholder_only_sections_emit_no_labels():
    text = (
        "PUBLICATIONS\n"
        "\n"
        "GIẢI THƯỞNG\n"
        "Không có\n"
        "HONORS & AWARDS\n"
        "---\n"
        "N/A\n"
        "CÔNG BỐ KHOA HỌC\n"
        "Chưa có công bố\n"
        "SKILLS\n"
        "FastAPI, PostgreSQL"
    )
    redacted = _redact_all(text)
    for label in (
        SAFE_AWARD_LABEL,
        SAFE_PUBLICATION_PUBLISHED,
        SAFE_PUBLICATION_UNDER_REVIEW,
        SAFE_PUBLICATION_RESEARCH,
    ):
        assert label not in redacted
    assert "FastAPI, PostgreSQL" in redacted


def test_repeated_sections_merge_duplicate_labels():
    text = (
        "AWARDS\n"
        "- Best Student Award 2023, Synthetic University\n"
        "EXPERIENCE\n"
        "Backend Developer\n"
        "2023 - 2025\n"
        "Built REST APIs with Python.\n"
        "GIẢI THƯỞNG\n"
        "- Giải Nhì cuộc thi Lập trình 2024 https://contest.example.test/win/2024\n"
        "PUBLICATIONS\n"
        "- Published paper: Synthetic One, IEEE 2023\n"
        "BÀI BÁO KHOA HỌC\n"
        "- Đã công bố trên Tạp chí Khoa học Công nghệ, tập 5, số 2, 2024\n"
    )
    redacted = _redact_all(text)
    assert redacted.count(SAFE_AWARD_LABEL) == 2
    assert "Có giải thưởng trong cuộc thi lập trình" in redacted
    assert redacted.count(SAFE_PUBLICATION_PUBLISHED) == 1
    assert "Best Student Award" not in redacted
    assert "Giải Nhì" not in redacted
    assert "contest.example.test" not in redacted
    assert "Synthetic One" not in redacted
    assert "Tạp chí Khoa học" not in redacted
    assert "Built REST APIs with Python." in redacted


def test_software_publishing_and_work_achievements_are_not_falsely_redacted():
    text = (
        "WORK EXPERIENCE\n"
        "Mobile & Backend Engineer\n"
        "01/2023 - Present\n"
        "Responsibilities:\n"
        "- Published mobile app to Google Play Store and App Store.\n"
        "- Publish npm package @synthetic/ui-kit v2.0 and Docker image.\n"
        "- Implemented Pub/Sub messaging and published REST API documentation.\n"
        "- Xuất bản website bán hàng và công bố phiên bản v1.5 cho khách hàng.\n"
        "Achievements:\n"
        "- Reduced API latency by 45% and improved test coverage to 92%.\n"
        "- Shipped 12 production releases with zero downtime.\n"
        "SKILLS\n"
        "Python, Docker, Kafka, Power BI"
    )
    redacted = _redact_all(text)
    for label in (
        SAFE_AWARD_LABEL,
        SAFE_PUBLICATION_PUBLISHED,
        SAFE_PUBLICATION_UNDER_REVIEW,
        SAFE_PUBLICATION_RESEARCH,
    ):
        assert label not in redacted
    assert "Published mobile app to Google Play Store" in redacted
    assert "Publish npm package" in redacted
    assert "Xuất bản website bán hàng" in redacted
    assert "Reduced API latency by 45%" in redacted
    assert "Python, Docker, Kafka, Power BI" in redacted


def test_two_column_pdf_redacts_publications_awards_links_annots_and_xmp(tmp_path: Path):
    source = tmp_path / "two_col_cv.pdf"
    destination = tmp_path / "anon_cv.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    # Left column: Publications and Awards with clickable DOI/award links
    page.insert_text((40, 80), "PUBLICATIONS", fontsize=11)
    page.insert_text(
        (40, 100),
        "Synthetic Author. Novel Privacy Model.\n"
        "Published in IEEE Access, 2024.\n"
        "https://doi.org/10.1109/SYNTH.2024.0001\n"
        "Second Manuscript Under Review at ICML 2025.",
        fontsize=9,
    )
    page.insert_link(
        {
            "kind": pymupdf.LINK_URI,
            "from": pymupdf.Rect(40, 118, 250, 134),
            "uri": "https://doi.org/10.1109/SYNTH.2024.0001",
        }
    )
    page.insert_text((40, 210), "HONORS & AWARDS", fontsize=11)
    page.insert_text(
        (40, 230),
        "- First Prize National Synthetic Contest 2024\n"
        "- Best Capstone Award, Alpha Org 2023\n"
        "https://awards.example.test/winner/42",
        fontsize=9,
    )
    page.insert_link(
        {
            "kind": pymupdf.LINK_URI,
            "from": pymupdf.Rect(40, 252, 250, 268),
            "uri": "https://awards.example.test/winner/42",
        }
    )
    # Right column: Skills and Experience must remain untouched!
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
    # Add PDF sticky-note annotation and XMP XML metadata carrying original paper/award titles
    annot = page.add_text_annot((50, 95), "Novel Privacy Model - First Prize National Synthetic Contest")
    annot.set_info(title="Synthetic Author", subject="Novel Privacy Model")
    annot.update()
    doc.set_metadata({"title": "Novel Privacy Model", "author": "Synthetic Author"})
    doc.set_xml_metadata(
        '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        "<rdf:Description><dc:title>Novel Privacy Model</dc:title></rdf:Description></rdf:RDF></x:xmpmeta>"
    )
    doc.save(source)
    doc.close()

    create_anonymized_pdf(source, destination, Policy(), tmp_path)
    assert destination.is_file()

    out = pymupdf.open(destination)
    try:
        out_page = out[0]
        extracted = out_page.get_text()
        for leaked in (
            "Novel Privacy Model",
            "IEEE Access",
            "10.1109/SYNTH.2024.0001",
            "Second Manuscript",
            "ICML 2025",
            "First Prize National Synthetic Contest",
            "Best Capstone Award",
            "Alpha Org",
            "awards.example.test",
        ):
            assert leaked not in extracted
            assert out_page.search_for(leaked) == []
        assert extracted.count(SAFE_PUBLICATION_PUBLISHED) == 1
        assert extracted.count(SAFE_PUBLICATION_UNDER_REVIEW) == 1
        assert extracted.count(SAFE_AWARD_LABEL) == 1
        # Neighboring right column remains intact
        assert "Python, FastAPI, PostgreSQL, Selenium" in extracted
        assert "Published mobile app releases to Play Store" in extracted
        assert "Built automated API regression tests" in extracted
        # Clickable links, comments/annotations, Info metadata, and XMP XML metadata are sanitized
        assert out_page.get_links() == []
        assert list(out_page.annots() or []) == []
        assert out.metadata.get("title") == "Anonymized CV"
        assert "Novel Privacy Model" not in (out.get_xml_metadata() or "")
    finally:
        out.close()


def test_flatten_pdf_preserves_vietnamese_safe_labels(tmp_path: Path):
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


def test_combined_publications_awards_scholarships_additional_achievements_and_summary_pdf(tmp_path: Path):
    """Regression for LaTeX/academic CV patterns: combined heading, numbered sub-bullets,
    Academic Scholarships inside Education, Additional Research Achievements, and Summary mentions."""
    source = tmp_path / "academic_cv.pdf"
    destination = tmp_path / "academic_anon.pdf"
    doc = pymupdf.open()
    page1 = doc.new_page(width=595, height=842)
    page1.insert_text(
        (50, 50),
        "Professional Summary\n"
        "Computer Science student with experience in Computer Vision and Edge AI.\n"
        "Research experience in Edge AI and medical image analysis, with two international conference papers,\n"
        "including a first-author paper accepted at SYNTHCONF 2026 (Best Oral Presentation Award) and a\n"
        "first-author paper published in IEEE Xplore (SYNTHAI 2026).\n"
        "\n"
        "Education\n"
        "Bachelor's Program in Computer Science\n"
        "Cumulative GPA: 3.26 / 4.00\n"
        "Academic Scholarships:\n"
        "- Semester 1, Academic Year 2025-2026 (Semester GPA: 3.79 / 4.00).\n"
        "- Semester 2, Academic Year 2025-2026 (Semester GPA: 3.66 / 4.00).\n"
        "\n"
        "Work Experience\n"
        "IT Staff\n"
        "Aug 2024 - Apr 2026\n"
        "- Maintained IT operations and supported core software systems.\n"
        "\n"
        "Publications & Research Awards\n"
        "[1] An Event-Driven Edge AI System for Multi-Camera Surveillance 2026\n"
        "- (First Author) and co-authors.\n"
        "- The 3rd International Conference on Synthetic Tech (SYNTHCONF 2026).\n"
        "- Status: Accepted without revision; awaiting publication.\n"
        "- Best Oral Presentation Award - Track A, SYNTHCONF 2026.\n"
        "[2] A Modular Two-Stage Pipeline for Synthetic Medical Imaging 2026\n"
        "- Alpha Author, Beta Author, Gamma Author.\n"
        "- International Conference on Synthetic AI (SYNTHAI 2026), Country, April 27-28, 2026.\n"
        "- Published in IEEE Xplore.\n"
        "- Track: Healthcare Engineering and Biomedical AI.\n"
        "\n"
        "Technical Skills\n"
        "Programming Languages: Python, Java, C/C++\n"
        "Model Deployment: TensorFlow Lite, ONNX Runtime\n",
        fontsize=9,
    )
    page2 = doc.new_page(width=595, height=842)
    page2.insert_text(
        (50, 50),
        "Additional Research Achievements\n"
        "- Promising Award - Student Scientific Research Conference 2025, Volume II.\n"
        "- Potential Award - Student Scientific Research Conference 2025, Volume II.\n"
        "- Promising Award - Student Scientific Research Conference 2026, Volume I.\n"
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
        for leaked in (
            "SYNTHCONF",
            "SYNTHAI",
            "IEEE Xplore",
            "Best Oral Presentation Award",
            "two international conference papers",
            "Semester 1, Academic Year",
            "Semester 2, Academic Year",
            "An Event-Driven Edge AI System",
            "Modular Two-Stage Pipeline",
            "Alpha Author",
            "Beta Author",
            "Gamma Author",
            "Accepted without revision",
            "Healthcare Engineering and Biomedical AI",
            "Promising Award",
            "Potential Award",
            "Student Scientific Research Conference",
        ):
            assert leaked not in full_text, f"Leaked text found: {leaked!r}\n---\n{full_text}"
        assert full_text.count(SAFE_PUBLICATION_PUBLISHED) == 1
        assert full_text.count(SAFE_AWARD_LABEL) == 1
        assert SAFE_PUBLICATION_RESEARCH not in full_text
        assert SAFE_PUBLICATION_UNDER_REVIEW not in full_text
        # Non-sensitive adjacent sections remain intact
        assert "Bachelor's Program in Computer Science" in full_text
        assert "Cumulative GPA: 3.26 / 4.00" in full_text
        assert "Maintained IT operations" in full_text
        assert "Python, Java, C/C++" in full_text
        assert "Edge Artificial Intelligence, Computer Vision, Deep Learning." in full_text
    finally:
        out.close()
