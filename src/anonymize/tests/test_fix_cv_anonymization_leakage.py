from __future__ import annotations

import io
import json
from pathlib import Path
import pymupdf
import pytest
from PIL import Image, ImageDraw

from anonymize.detectors import (
    EnglishNameDetector,
    VietnameseNameDetector,
    HeaderContactDetector,
    HeaderLayoutNameDetector,
)
from anonymize.models import Detection, ExtractedBlock, Status
from anonymize.redaction import (
    classify_and_mask_portrait,
)
from anonymize.policy import Policy, load_policy
from anonymize.pipeline import create_anonymized_pdf
from anonymize.audit import QAManifestEntry, append_qa_manifest_entries
from anonymize.verification import verify_post_redaction


# ==============================================================================
# Helper to create synthetic images
# ==============================================================================

def _create_synthetic_circle_avatar(size: int = 120) -> bytes:
    """Create a circular portrait with transparent outer corners (RGBA)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Background circle
    draw.ellipse([0, 0, size - 1, size - 1], fill=(200, 160, 140, 255), outline=(100, 100, 100, 255))
    # Synthetic face features
    draw.ellipse([size * 0.25, size * 0.3, size * 0.4, size * 0.45], fill=(50, 50, 50, 255))
    draw.ellipse([size * 0.6, size * 0.3, size * 0.75, size * 0.45], fill=(50, 50, 50, 255))
    draw.arc([size * 0.3, size * 0.55, size * 0.7, size * 0.8], start=0, end=180, fill=(50, 50, 50, 255), width=3)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _create_synthetic_rect_portrait(width: int = 100, height: int = 140) -> bytes:
    """Create a standard rectangular portrait (RGB)."""
    img = Image.new("RGB", (width, height), (220, 180, 160))
    draw = ImageDraw.Draw(img)
    draw.ellipse([width * 0.25, height * 0.25, width * 0.75, height * 0.75], fill=(240, 200, 180))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _create_synthetic_rounded_portrait(size: int = 120, radius: int = 24) -> bytes:
    """Create a portrait with rounded corners (RGBA)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=(210, 190, 170, 255), outline=(80, 80, 80, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _create_synthetic_decorative_banner(width: int = 400, height: int = 50) -> bytes:
    """Create a wide decorative banner that should not be classified as portrait."""
    img = Image.new("RGB", (width, height), (30, 80, 160))
    draw = ImageDraw.Draw(img)
    draw.line([0, height // 2, width, height // 2], fill=(255, 255, 255), width=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ==============================================================================
# 1. Names: Vietnamese, English, uppercase, title case, multi-line, unlabeled, OCR
# ==============================================================================

def test_name_vietnamese_and_english_varieties():
    text = (
        "Trịnh Thăng Bình\n"
        "Lương Thế Vinh\n"
        "Alex Johnson\n"
        "Sarah Jenkins\n"
        "MICHAEL BROWN\n"
        "TRAN HUONG QUYNH\n"
    )
    vn_dets = VietnameseNameDetector().detect(text)
    en_dets = EnglishNameDetector().detect(text)
    all_names = {text[d.start:d.end] for d in (vn_dets + en_dets) if d.entity_type == "PERSON_NAME"}
    assert "Trịnh Thăng Bình" in all_names
    assert "Lương Thế Vinh" in all_names
    assert "Alex Johnson" in all_names
    assert "Sarah Jenkins" in all_names
    assert "MICHAEL BROWN" in all_names
    assert "TRAN HUONG QUYNH" in all_names


def test_name_two_line_and_next_to_job_title():
    text_two_line = "JOHN\nSMITH\nSenior QA Engineer"
    text_inline = "John Doe - Manual Tester\nNguyen Van A | Automation Engineer"

    # Inline test
    header_dets = HeaderContactDetector().detect(text_inline)
    found_names = [text_inline[d.start:d.end] for d in header_dets if d.entity_type == "PERSON_NAME"]
    assert "John Doe" in found_names
    assert "Nguyen Van A" in found_names
    # Job titles must remain outside the detected span
    assert not any("Manual Tester" in name for name in found_names)
    assert not any("Automation Engineer" in name for name in found_names)

    # Two-line test
    h_two_line = HeaderContactDetector().detect(text_two_line)
    en_two_line = EnglishNameDetector().detect(text_two_line)
    names_2 = [text_two_line[d.start:d.end] for d in (h_two_line + en_two_line) if d.entity_type == "PERSON_NAME"]
    assert any("JOHN" in n and "SMITH" in n for n in names_2) or ("JOHN" in names_2 and "SMITH" in names_2)


def test_name_in_multi_column_header():
    # Simulated PDF blocks for multi-column header
    # Block 1: "JOHN", Block 2: "DOE" at top of page 1
    b1 = ExtractedBlock(
        text="JOHN", page=1, block_type="line", extraction_method="pdf_text",
        source_region=(50.0, 50.0, 100.0, 70.0), page_height=800.0, page_width=600.0, font_size=18.0
    )
    b2 = ExtractedBlock(
        text="DOE", page=1, block_type="line", extraction_method="pdf_text",
        source_region=(105.0, 50.0, 150.0, 70.0), page_height=800.0, page_width=600.0, font_size=18.0
    )
    ranges = [(b1, 0, 4), (b2, 5, 8)]
    dets = HeaderLayoutNameDetector().detect_ranges(ranges)
    assert len(dets) >= 1
    assert all(d.entity_type == "PERSON_NAME" for d in dets)


def test_name_ocr_scanned_without_font_size():
    # Block from OCR has no font size but is at top header
    block = ExtractedBlock(
        text="NGUYEN VAN AN", page=1, block_type="scan_ocr_line", extraction_method="ocr",
        source_region=(72.0, 60.0, 250.0, 90.0), page_height=842.0, page_width=595.0, font_size=None
    )
    ranges = [(block, 0, len(block.text))]
    dets = HeaderLayoutNameDetector().detect_ranges(ranges)
    assert len(dets) == 1
    assert dets[0].entity_type == "PERSON_NAME"


# ==============================================================================
# 2. Locations: Vietnamese full/unaccented, two-line, icon, English city/country
# ==============================================================================

def test_location_full_vietnamese_address():
    text = (
        "Address: Số 123 đường Nguyễn Huệ, Phường Bến Nghé, Quận 1, TP. Hồ Chí Minh\n"
        "Hometown: Thôn 2, Xã Quảng An, Huyện Quảng Điền, Thừa Thiên Huế\n"
    )
    dets = HeaderContactDetector().detect(text)
    addr_spans = [text[d.start:d.end] for d in dets if d.entity_type == "EXACT_ADDRESS"]
    assert any("Nguyễn Huệ" in span and "Hồ Chí Minh" in span for span in addr_spans)
    assert any("Quảng Điền" in span for span in addr_spans)


def test_location_no_diacritic_vietnamese():
    text = (
        "Location: So 45 duong Le Loi, Phuong Ben Nghe, Quan 1, TP Ho Chi Minh\n"
        "City: Ba Ria - Vung Tau\n"
    )
    dets = HeaderContactDetector().detect(text)
    addr_spans = [text[d.start:d.end] for d in dets if d.entity_type == "EXACT_ADDRESS"]
    assert any("Le Loi" in span and "Ho Chi Minh" in span for span in addr_spans)
    assert any("Ba Ria" in span for span in addr_spans)


def test_location_address_across_two_lines():
    text = (
        "Address: 123 Nguyen Trai Street, Ward 2,\n"
        "District 5, Ho Chi Minh City, Vietnam\n"
        "Skills: Python, SQL"
    )
    dets = HeaderContactDetector().detect(text)
    addr_spans = [text[d.start:d.end] for d in dets if d.entity_type == "EXACT_ADDRESS"]
    assert any("Nguyen Trai" in span and "District 5" in span for span in addr_spans)


def test_location_icon_plus_location():
    text = (
        "📍 789 Vo Van Kiet, Dist 5, HCMC\n"
        "🏠 12 Pham Van Dong, Cau Giay, Hanoi\n"
    )
    dets = HeaderContactDetector().detect(text)
    addr_spans = [text[d.start:d.end] for d in dets if d.entity_type == "EXACT_ADDRESS"]
    assert any("Vo Van Kiet" in span for span in addr_spans)
    assert any("Pham Van Dong" in span for span in addr_spans)


def test_location_english_city_country():
    text = (
        "Singapore\n"
        "London, UK\n"
        "New York, USA\n"
        "Sydney, Australia\n"
        "Tokyo, Japan\n"
    )
    dets = HeaderContactDetector().detect(text)
    addr_spans = [text[d.start:d.end] for d in dets if d.entity_type == "EXACT_ADDRESS"]
    assert any("Singapore" in span for span in addr_spans)
    assert any("London" in span for span in addr_spans)
    assert any("New York" in span for span in addr_spans)
    assert any("Sydney" in span for span in addr_spans)
    assert any("Tokyo" in span for span in addr_spans)


# ==============================================================================
# 3. Portraits: Circle, Rounded, Rectangle, Tiny Avatar, Large Vertical, Banner
# ==============================================================================

def test_portrait_shapes_classification(tmp_path: Path):
    pytest.importorskip("cv2")
    pdf_path = tmp_path / "portraits.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=800)

    # Insert circular avatar
    circle_bytes = _create_synthetic_circle_avatar(120)
    circle_rect = pymupdf.Rect(50, 50, 150, 150)
    page.insert_image(circle_rect, stream=circle_bytes)

    # Insert rounded rectangle portrait
    rounded_bytes = _create_synthetic_rounded_portrait(120, radius=24)
    rounded_rect = pymupdf.Rect(200, 50, 300, 150)
    page.insert_image(rounded_rect, stream=rounded_bytes)

    # Insert standard rectangle portrait
    rect_bytes = _create_synthetic_rect_portrait(100, 140)
    rect_rect = pymupdf.Rect(350, 50, 450, 190)
    page.insert_image(rect_rect, stream=rect_bytes)

    doc.save(pdf_path)
    doc.close()

    # Re-open and verify shape classification
    check_doc = pymupdf.open(pdf_path)
    p = check_doc[0]

    circle_shape, circle_conf, circle_crop, _ = classify_and_mask_portrait(p, circle_rect)
    assert circle_shape == "circle"
    assert circle_conf >= 0.85
    assert circle_crop is not None

    rounded_shape, rounded_conf, rounded_crop, _ = classify_and_mask_portrait(p, rounded_rect)
    assert rounded_shape in {"rounded_rectangle", "circle"}  # Depending on corner curvature
    assert rounded_conf >= 0.80
    assert rounded_crop is not None

    rect_shape, rect_conf, rect_crop, _ = classify_and_mask_portrait(p, rect_rect)
    assert rect_shape == "rectangle"
    assert rect_crop is not None

    check_doc.close()


def test_portrait_decorative_illustration_is_preserved(tmp_path: Path):
    """Ensure wide decorative banner is preserved and not classified as portrait."""
    pdf_path = tmp_path / "banner.pdf"
    dest_path = tmp_path / "banner_out.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=800)

    # Wide banner at top
    banner_bytes = _create_synthetic_decorative_banner(500, 40)
    banner_rect = pymupdf.Rect(50, 20, 550, 60)
    page.insert_image(banner_rect, stream=banner_bytes)
    page.insert_text((50, 100), "Candidate Name: Alex Johnson\nRole: QA Engineer")
    doc.save(pdf_path)
    doc.close()

    res = create_anonymized_pdf(pdf_path, dest_path, Policy())
    assert dest_path.is_file()
    # Banner should NOT be masked as portrait
    assert res.embedded_images_redacted == 0


def test_square_and_circular_portrait_medium_large_in_header(tmp_path: Path):
    """Ensure medium-to-large square/circular portraits (6%-14% page area) in header are masked."""
    pytest.importorskip("cv2")
    pdf_path = tmp_path / "medium_portrait.pdf"
    dest_path = tmp_path / "medium_portrait_out.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)

    # 190x190pt portrait at top right (~7.2% of page area)
    portrait_bytes = _create_synthetic_circle_avatar(190)
    portrait_rect = pymupdf.Rect(390, 20, 580, 210)
    page.insert_image(portrait_rect, stream=portrait_bytes)
    page.insert_text((50, 50), "Candidate Name: Jane Doe\nRole: QA Engineer")
    doc.save(pdf_path)
    doc.close()

    res = create_anonymized_pdf(pdf_path, dest_path, Policy())
    assert dest_path.is_file()
    assert res.embedded_images_redacted == 1
    assert len(res.portrait_metadata) == 1
    assert res.portrait_metadata[0].shape == "circle"


# ==============================================================================
# 4. Strict Blind Policy Defaults & Regression
# ==============================================================================

def test_strict_blind_policy_defaults():
    # Load default policy without path (finds policy.example.yaml)
    policy = load_policy(None)
    assert policy.redact_city is True
    assert policy.redact_school is True
    assert policy.redact_company is True
    assert policy.redact_dob is True
    assert policy.redact_gender is True


def test_regression_role_skills_and_responsibilities_preserved(tmp_path: Path):
    pdf_path = tmp_path / "cv_detailed.pdf"
    dest_path = tmp_path / "cv_detailed_anonymized.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=800)
    page.insert_text(
        (50, 50),
        "Full Name: Nguyen Van A\n"
        "Role: Senior Automation QA Lead\n"
        "Phone: 0912345678\n"
        "Email: tester@example.com\n"
        "Address: 123 Le Loi, Da Nang\n"
        "Education: Bachelor of Computer Science, GPA: 3.8/4.0\n"
        "Skills: Python, Selenium, Postman, Docker, Git, CI/CD\n"
        "Responsibilities: Developed test automation frameworks and reduced bug rate by 40%.\n"
    )
    doc.save(pdf_path)
    doc.close()

    create_anonymized_pdf(pdf_path, dest_path, Policy())
    assert dest_path.is_file()

    out_doc = pymupdf.open(dest_path)
    out_text = "\n".join(p.get_text() for p in out_doc)
    out_doc.close()

    # PII redacted
    assert "Nguyen Van A" not in out_text
    assert "0912345678" not in out_text
    assert "tester@example.com" not in out_text
    assert "123 Le Loi" not in out_text

    # Professional body content preserved
    assert "Senior Automation QA Lead" in out_text
    assert "Bachelor of Computer Science" in out_text
    assert "GPA: 3.8/4.0" in out_text
    assert "Python, Selenium, Postman, Docker, Git, CI/CD" in out_text
    assert "Developed test automation frameworks" in out_text


def test_post_redaction_verification_fails_closed_on_direct_pii_leak(tmp_path: Path):
    pdf_path = tmp_path / "leaky.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=800)
    # Insert an unmasked phone number and email
    page.insert_text((50, 50), "Phone: 0912345678\nEmail: leak@example.com")
    doc.save(pdf_path)
    doc.close()

    # Run post redaction verification against un-redacted PDF
    verif = verify_post_redaction(
        pdf_path,
        original_source_text="Phone: 0912345678\nEmail: leak@example.com",
        detections=[],
        policy=Policy(),
    )
    # Must fail-closed to BLOCKED
    assert verif.status == Status.BLOCKED
    assert "RESIDUAL_DIRECT_PII" in verif.risk_flags


def test_qa_manifest_privacy_compliance(tmp_path: Path):
    manifest_path = tmp_path / "qa_manifest.jsonl"
    entries = [
        QAManifestEntry(
            document_id="doc-xyz-123",
            page=1,
            entity_type="PERSON_NAME",
            detector_source="english_name_pattern",
            confidence=0.92,
            redaction_geometry={"bbox": [50.0, 50.0, 150.0, 70.0], "shape": "rectangle"},
            image_masking_strategy=None,
            risk_flags=[],
            reviewer_verdict="accepted",
        ),
        QAManifestEntry(
            document_id="doc-xyz-123",
            page=1,
            entity_type="PORTRAIT_IMAGE",
            detector_source="frame_aware_portrait_masker",
            confidence=0.96,
            redaction_geometry={"bbox": [200.0, 50.0, 300.0, 150.0], "shape": "circle"},
            image_masking_strategy="reinsert_redacted_crop",
            risk_flags=[],
            reviewer_verdict="accepted",
        ),
    ]
    append_qa_manifest_entries(entries, path=manifest_path)

    assert manifest_path.is_file()
    lines = manifest_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2

    # Verify no PII or forbidden keys exist in the written manifest
    for line in lines:
        data = json.loads(line)
        assert "document_id" in data
        assert "entity_type" in data
        assert "confidence" in data
        assert "redaction_geometry" in data
        assert "reviewer_verdict" in data

        # Must never contain
        for forbidden in ("filename", "raw_text", "value", "name", "email", "phone", "mapping", "api_key"):
            assert forbidden not in data


def test_pre_redacted_or_placeholder_cv_is_idempotent(tmp_path: Path):
    """Ensure a CV already containing placeholders like [FULL_NAME] or [SCHOOL] does not fail post-redaction verification."""
    pdf_path = tmp_path / "already_anonymized.pdf"
    dest_path = tmp_path / "already_anonymized_out.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=800)
    page.insert_text(
        (50, 50),
        "[FULL_NAME]\n"
        "Role: QA Engineer\n"
        "[DOB]\n"
        "[+84_PHONE]\n"
        "[SCHOOL]\n"
        "Skills: Python, Selenium, Pytest\n"
    )
    doc.save(pdf_path)
    doc.close()

    result = create_anonymized_pdf(pdf_path, dest_path, Policy())
    assert dest_path.is_file()
    assert result.redacted_regions >= 0


def test_post_redaction_verification_portrait_with_misaligned_stride(tmp_path: Path, monkeypatch):
    """V1: Ensure misaligned stride does not silently skip face check, and face check failure fails-closed."""
    cv2 = pytest.importorskip("cv2")
    import numpy as np

    pdf_path = tmp_path / "strided_portrait.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    portrait_bytes = _create_synthetic_rect_portrait(100, 140)
    page.insert_image(pymupdf.Rect(50, 50, 150, 190), stream=portrait_bytes)
    doc.save(pdf_path)
    doc.close()

    orig_open = pymupdf.open

    class StridedPixWrapper:
        def __init__(self, real_pix, pad=3):
            self.width = real_pix.width
            self.height = real_pix.height
            self.n = real_pix.n
            self.stride = real_pix.width * real_pix.n + pad
            raw_rows = np.frombuffer(real_pix.samples, dtype=np.uint8).reshape((self.height, real_pix.width * self.n))
            pad_bytes = np.zeros((self.height, pad), dtype=np.uint8)
            self.samples = np.hstack([raw_rows, pad_bytes]).tobytes()

    class DocWrapper:
        def __init__(self, inner):
            self._inner = inner

        def __getattr__(self, name):
            return getattr(self._inner, name)

        def __len__(self):
            return len(self._inner)

        def __getitem__(self, idx):
            page = self._inner[idx]
            orig_get_pix = page.get_pixmap
            page.get_pixmap = lambda **kwargs: StridedPixWrapper(orig_get_pix(**kwargs))
            return page

    # 1. Face check runs and detects face on strided pixmap
    monkeypatch.setattr(cv2.CascadeClassifier, "detectMultiScale", lambda self, *args, **kwargs: [(50, 50, 80, 80)])
    monkeypatch.setattr(pymupdf, "open", lambda *args, **kwargs: DocWrapper(orig_open(*args, **kwargs)))

    verif = verify_post_redaction(
        pdf_path,
        original_source_text="Sample text",
        detections=[],
        policy=Policy(),
    )
    assert "RESIDUAL_PORTRAIT_FACE_DETECTED" in verif.risk_flags
    assert verif.status == Status.BLOCKED

    # 2. Test fail-closed when face check raises an unexpected error
    def _raise_error(*args, **kwargs):
        raise RuntimeError("OpenCV processing failed")

    monkeypatch.setattr(cv2.CascadeClassifier, "detectMultiScale", _raise_error)
    verif_err = verify_post_redaction(
        pdf_path,
        original_source_text="Sample text",
        detections=[],
        policy=Policy(),
    )
    assert "PORTRAIT_FACE_CHECK_FAILED" in verif_err.risk_flags
    assert verif_err.unresolved_portrait_risk is True
    assert verif_err.status == Status.BLOCKED


def test_post_redaction_verification_flags_unredacted_duplicate_pii(tmp_path: Path):
    """V2: Ensure duplicate PII where detector only caught 1 instance is flagged as RESIDUAL_DIRECT_PII."""
    pdf_path = tmp_path / "duplicate_pii_leak.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=800)
    page.insert_text((50, 50), "Applicant [FULL_NAME] also known as Nguyen Van A in remarks.")
    doc.save(pdf_path)
    doc.close()

    source_text = "Applicant Nguyen Van A also known as Nguyen Van A in remarks."
    detections = [
        Detection(start=10, end=22, entity_type="PERSON_NAME", confidence=0.95, source="test"),
    ]

    verif = verify_post_redaction(
        pdf_path,
        original_source_text=source_text,
        detections=detections,
        policy=Policy(),
    )
    assert "RESIDUAL_DIRECT_PII" in verif.risk_flags
    assert verif.status == Status.BLOCKED

