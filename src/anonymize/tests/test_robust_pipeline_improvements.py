from __future__ import annotations

from pathlib import Path
from collections import Counter
import pytest

from anonymize.detectors.header_rules import HeaderContactDetector, HeaderLayoutNameDetector
from anonymize.detectors.name_linker import propagate_name_and_contact_aliases
from anonymize.intake.docx_converter import check_docx_pdf_drift
from anonymize.models import Detection, ExtractedBlock, Status
from anonymize.verification.verifier import _levenshtein_distance, verify_post_redaction
from anonymize.policy import Policy


def test_levenshtein_distance_helper():
    assert _levenshtein_distance("0912345678", "0912345678") == 0
    assert _levenshtein_distance("0912345678", "091234567") == 1
    assert _levenshtein_distance("0912345678", "0912345679") == 1
    assert _levenshtein_distance("0912345678", "09123456") == 2
    assert _levenshtein_distance("nguyen", "nguyen") == 0
    assert _levenshtein_distance("nguyen", "nguye") == 1


def test_name_linker_email_username_and_aliases():
    text = (
        "Ứng viên: Lê Thành Đạo\n"
        "Email: daole@example.com\n"
        "GitHub: https://github.com/daole\n"
        "Chúng tôi phát triển hệ thống bảo mật an toàn cao bằng AI và QA.\n"
        "Người phụ trách: Đạo\n"
    )
    email_str = "daole@example.com"
    email_start = text.index(email_str)
    name_str = "Lê Thành Đạo"
    name_start = text.index(name_str)

    detections = [
        Detection(start=name_start, end=name_start + len(name_str), entity_type="PERSON_NAME", confidence=0.9, source="manual"),
        Detection(start=email_start, end=email_start + len(email_str), entity_type="EMAIL", confidence=0.95, source="manual"),
    ]
    propagated = propagate_name_and_contact_aliases(text, detections)

    # 1. Email username "daole" in github url should be detected
    found_sources = {d.source for d in propagated}
    assert "email_username_alias" in found_sources

    # 2. "an toàn", "AI", "QA" should NOT be detected as person names
    detected_texts = [text[d.start:d.end] for d in propagated]
    assert "an toàn" not in detected_texts
    assert "AI" not in detected_texts
    assert "QA" not in detected_texts

    # 3. "Đạo" in "Người phụ trách: Đạo" has name context, should be detected
    assert any(t == "Đạo" for t in detected_texts)


def test_header_layout_name_detector_column_aware():
    detector = HeaderLayoutNameDetector()
    # Simulate a 2-column sidebar layout where the name is at y = 180 on a 600pt page (y ratio = 0.30)
    # With the old rigid y <= 0.22 limit this was missed.
    block = ExtractedBlock(
        page=1,
        block_type="text",
        text="NGUYEN VAN AN",
        extraction_method="pdf_text",
        quality=1.0,
        source_region=(40.0, 180.0, 220.0, 205.0),
        page_height=600.0,
        font_size=16.0,
        layout_column="left",
        reading_order=1,
    )
    ranges = [(block, 0, len(block.text))]
    findings = detector.detect_ranges(ranges)
    assert len(findings) == 1
    assert findings[0].entity_type == "PERSON_NAME"


def test_header_contact_name_filter_rejection():
    # Section headings, technical keywords, and single words must be rejected
    assert not HeaderContactDetector._matches_name_filter("KINH NGHIỆM LÀM VIỆC")
    assert not HeaderContactDetector._matches_name_filter("PYTHON DEVELOPER")
    assert not HeaderContactDetector._matches_name_filter("JAVA")
    assert not HeaderContactDetector._matches_name_filter("HỌ VÀ TÊN:")
    assert not HeaderContactDetector._matches_name_filter("PROJECT DESCRIPTION")

    # Valid candidate names
    assert HeaderContactDetector._matches_name_filter("Nguyễn Văn An")
    assert HeaderContactDetector._matches_name_filter("TRAN THI MAI")
    assert HeaderContactDetector._matches_name_filter("John Smith")


def test_docx_pdf_drift_numeric_and_text_mismatch(tmp_path):
    docx_file = tmp_path / "test.docx"
    pdf_file = tmp_path / "test.pdf"

    # Create a dummy docx using python-docx
    import docx
    import pymupdf

    doc = docx.Document()
    doc.add_paragraph("Nguyen Van A")
    doc.add_paragraph("Phone: 0912345678")
    doc.add_paragraph("Year: 2024")
    doc.save(docx_file)

    # 1. Matching PDF
    pdf_doc = pymupdf.open()
    page = pdf_doc.new_page()
    page.insert_text((50, 50), "Nguyen Van A\nPhone: 0912345678\nYear: 2024")
    pdf_doc.save(pdf_file)
    pdf_doc.close()

    res = check_docx_pdf_drift(docx_file, pdf_file)
    assert res["is_valid"]
    assert res["risk_flags"] == []

    # 2. PDF missing numeric token (e.g. phone dropped during conversion)
    pdf_missing_num = tmp_path / "test_missing_num.pdf"
    pdf_doc2 = pymupdf.open()
    page2 = pdf_doc2.new_page()
    page2.insert_text((50, 50), "Nguyen Van A\nPhone: \nYear: 2024")
    pdf_doc2.save(pdf_missing_num)
    pdf_doc2.close()

    res_num = check_docx_pdf_drift(docx_file, pdf_missing_num)
    assert not res_num["is_valid"]
    assert "DOCX_CONVERSION_NUMERIC_DRIFT" in res_num["risk_flags"]


def test_post_redaction_targeted_fuzzy_catches_under_redacted_phone(tmp_path):
    import pymupdf

    pdf_file = tmp_path / "under_redacted.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    # Leaked 9 digits of a 10 digit phone number (Levenshtein distance = 1)
    page.insert_text((50, 50), "Contact: 091234567")
    doc.save(pdf_file)
    doc.close()

    source_text = "Contact: 0912345678"
    detections = [
        Detection(start=9, end=19, entity_type="PHONE", confidence=0.95, source="manual"),
    ]

    res = verify_post_redaction(pdf_file, source_text, detections, policy=Policy())
    assert res.status == Status.BLOCKED
    assert "RESIDUAL_DIRECT_PII" in res.risk_flags


def test_image_regions_does_not_skip_duplicate_coordinates_across_pages(tmp_path):
    import pymupdf
    from anonymize.redaction.pdf import _image_regions
    from PIL import Image
    from io import BytesIO

    # Create a small dummy image
    img = Image.new("RGB", (60, 60), color=(100, 100, 100))
    buf = BytesIO()
    img.save(buf, format="PNG")
    png_bytes = buf.getvalue()

    # Create a 2-page PDF with identical image coordinates at header
    doc = pymupdf.open()
    rect = pymupdf.Rect(40, 30, 100, 90)
    for _ in range(2):
        page = doc.new_page()
        page.insert_image(rect, stream=png_bytes)

    # In fallback or face detection, images with identical coordinates on page 1 and page 2
    # must not be deduplicated across pages
    pdf_path = tmp_path / "multi_page_same_rect.pdf"
    doc.save(pdf_path)
    doc.close()

    opened_doc = pymupdf.open(pdf_path)
    # Patch _has_face_in_pixmap to True for testing multi-page redaction
    from unittest.mock import patch
    with patch("anonymize.redaction.pdf._has_face_in_pixmap", return_value=True):
        regions = _image_regions(opened_doc)
    opened_doc.close()

    page_indices = {r[0] for r in regions}
    assert 0 in page_indices
    assert 1 in page_indices
    assert len(regions) == 2


def test_hybrid_vector_ocr_detects_unextracted_vector_text():
    import pymupdf
    from unittest.mock import patch
    from anonymize.extractors.pdf import _extract_hybrid_vector_ocr_blocks
    from anonymize.extractors.ocr import OcrResult, OcrWord

    # Mock page with drawings
    class FakePage:
        rect = pymupdf.Rect(0, 0, 500, 700)
        def get_drawings(self):
            return [{"rect": pymupdf.Rect(50, 50, 200, 80)}]
        def get_images(self):
            return []
        def get_pixmap(self, **kwargs):
            return pymupdf.Pixmap(pymupdf.csRGB, pymupdf.Rect(0, 0, 100, 100), 0)
        def get_text(self, mode, clip=None):
            # Simulate empty text layer at clip rectangle
            return ""

    fake_ocr = OcrResult(
        text="test.vector@example.com",
        quality=0.95,
        word_count=1,
        words=(
            OcrWord(text="test.vector@example.com", left=100, top=100, width=300, height=40, line_key=(0, 0, 1), confidence=0.95),
        ),
    )

    with patch("anonymize.extractors.ocr.run_local_ocr", return_value=fake_ocr):
        blocks = _extract_hybrid_vector_ocr_blocks(FakePage(), 1, "vie+eng", 0)

    assert len(blocks) == 1
    assert blocks[0].block_type == "ocr_vector_line"
    assert "test.vector@example.com" in blocks[0].text
    assert blocks[0].extraction_method == "ocr"
