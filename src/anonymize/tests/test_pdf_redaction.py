from pathlib import Path

import pymupdf
import pytest

from anonymize.pipeline import create_anonymized_pdf
from anonymize.policy import Policy
from anonymize.extractors.ocr import OcrResult, OcrWord
from anonymize.redaction import (
    PdfRedactionError,
    flatten_pdf_with_safe_text_layer,
    repair_residual_text_layer,
)
from anonymize.redaction import verify_pdf_redaction
from anonymize.models import Detection


def test_text_pdf_is_redacted_and_original_values_are_not_extractable(tmp_path: Path):
    source = tmp_path / "synthetic.pdf"
    destination = tmp_path / "safe.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "Full name: Jane Synthetic\nEmail: jane [at] example [dot] test\n"
        "Mobile: +84 901 234 567\nCCCD: 0123 456 789 01\nSkills: Python",
    )
    document.save(source)
    document.close()

    result = create_anonymized_pdf(source, destination, Policy(), tmp_path)

    assert destination.exists()
    assert result.redacted_regions >= 4
    output = pymupdf.open(destination)
    text = "\n".join(page.get_text() for page in output)
    output.close()
    assert "Jane Synthetic" not in text
    assert "901 234 567" not in text
    assert "0123 456 789 01" not in text
    assert "[FULL_NAME]" in text and "[EMAIL]" in text and "[+84_PHONE]" in text
    assert "Skills: Python" in text


def test_text_pdf_with_an_embedded_image_is_still_processed(tmp_path: Path):
    source = tmp_path / "with-image.pdf"
    destination = tmp_path / "safe.pdf"
    image = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 20, 20), False)
    image.clear_with(0xFF0000)
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "Email: image.synthetic@example.test\nSkills: Python")
    page.insert_image(pymupdf.Rect(72, 120, 120, 168), pixmap=image)
    document.save(source)
    document.close()

    result = create_anonymized_pdf(source, destination, Policy(), tmp_path)

    assert destination.exists()
    assert result.embedded_images_redacted == 1
    output = pymupdf.open(destination)
    text = "\n".join(page.get_text() for page in output)
    output.close()
    assert "[IMAGE-PERSONAL]" not in text


def test_full_page_background_image_is_not_masked_as_a_personal_photo(tmp_path: Path):
    source = tmp_path / "background-image.pdf"
    destination = tmp_path / "safe.pdf"
    image = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 20, 20), False)
    image.clear_with(0xEEEEEE)
    document = pymupdf.open()
    page = document.new_page()
    page.insert_image(page.rect, pixmap=image)
    page.insert_text((72, 72), "Email: background.synthetic@example.test\nSkills: Python")
    document.save(source)
    document.close()

    result = create_anonymized_pdf(source, destination, Policy(), tmp_path)

    assert destination.exists()
    assert result.embedded_images_redacted == 0


def test_large_header_illustration_is_not_masked_as_a_personal_photo(tmp_path: Path):
    source = tmp_path / "header-illustration.pdf"
    destination = tmp_path / "safe.pdf"
    image = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 20, 20), False)
    image.clear_with(0xEEEEEE)
    document = pymupdf.open()
    page = document.new_page()
    page.insert_image(pymupdf.Rect(20, 120, 270, 330), pixmap=image)
    page.insert_text((72, 72), "Email: illustration.synthetic@example.test\nSkills: Python")
    document.save(source)
    document.close()

    result = create_anonymized_pdf(source, destination, Policy(), tmp_path)

    assert destination.exists()
    assert result.embedded_images_redacted == 0


def test_large_vertical_header_portrait_is_masked(tmp_path: Path):
    source = tmp_path / "large-portrait.pdf"
    destination = tmp_path / "safe.pdf"
    image = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 20, 20), False)
    image.clear_with(0xFF0000)
    document = pymupdf.open()
    page = document.new_page()
    page.insert_image(pymupdf.Rect(20, 30, 185, 285), pixmap=image)
    page.insert_text((250, 72), "Email: portrait.synthetic@example.test\nSkills: Python")
    document.save(source)
    document.close()

    result = create_anonymized_pdf(source, destination, Policy(), tmp_path)

    assert destination.exists()
    assert result.embedded_images_redacted == 1


def test_tiny_square_avatar_in_the_top_header_is_masked(tmp_path: Path):
    source = tmp_path / "tiny-avatar.pdf"
    destination = tmp_path / "safe.pdf"
    image = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 20, 20), False)
    image.clear_with(0xFF0000)
    document = pymupdf.open()
    page = document.new_page()
    page.insert_image(pymupdf.Rect(550, 22, 565, 37), pixmap=image)
    page.insert_text((72, 72), "Email: avatar.synthetic@example.test\nSkills: Python")
    document.save(source)
    document.close()

    result = create_anonymized_pdf(source, destination, Policy(), tmp_path)

    assert destination.exists()
    assert result.embedded_images_redacted == 1


def test_second_page_image_is_not_masked_without_face_confirmation(tmp_path: Path):
    source = tmp_path / "second-page-image.pdf"
    destination = tmp_path / "safe.pdf"
    image = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 20, 20), False)
    image.clear_with(0xEEEEEE)
    document = pymupdf.open()
    first_page = document.new_page()
    first_page.insert_text((72, 72), "Email: first.synthetic@example.test")
    second_page = document.new_page()
    second_page.insert_image(pymupdf.Rect(450, 72, 510, 192), pixmap=image)
    second_page.insert_text((72, 72), "Skills: Python")
    document.save(source)
    document.close()

    result = create_anonymized_pdf(source, destination, Policy(), tmp_path)

    assert destination.exists()
    assert result.embedded_images_redacted == 0


def test_narrow_contact_fields_keep_their_placeholders(tmp_path: Path):
    source = tmp_path / "narrow-fields.pdf"
    destination = tmp_path / "safe.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "Date of birth: 01/02/1999\nGender: Female\n"
        "Address: 123 Synthetic Street\nSkills: Python",
    )
    document.save(source)
    document.close()

    create_anonymized_pdf(source, destination, Policy(), tmp_path)

    output = pymupdf.open(destination)
    text = "\n".join(page.get_text() for page in output)
    output.close()
    assert "[DOB]" in text
    assert "[GEN]" in text
    assert "[ADDRESS]" in text


def test_short_header_field_is_removed_when_search_box_touches_glyph_edge(tmp_path: Path):
    """Regression: tight PDF text boxes must not leave a short PII field behind."""
    source = tmp_path / "tight-header.pdf"
    destination = tmp_path / "safe.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "Gender: Female\nAddress: 123 Synthetic Street\nSkills: Python",
        fontsize=7,
    )
    document.save(source)
    document.close()

    create_anonymized_pdf(source, destination, Policy(), tmp_path)

    output = pymupdf.open(destination)
    text = "\n".join(page.get_text() for page in output)
    output.close()
    assert "Female" not in text
    assert "123 Synthetic Street" not in text
    assert "[GEN]" in text
    assert "[ADDRESS]" in text
    assert "Skills: Python" in text


def test_residual_text_repair_removes_known_direct_identifier(tmp_path: Path):
    """The repair pass uses existing detector evidence and leaves no raw value behind."""
    output = tmp_path / "residual.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "Email: repair.synthetic@example.test")
    document.save(output)
    document.close()

    source = "Email: repair.synthetic@example.test"
    start = source.index("repair.synthetic@example.test")
    detections = [
        Detection(
            start=start,
            end=start + len("repair.synthetic@example.test"),
            entity_type="EMAIL",
            confidence=0.99,
            source="test",
        )
    ]

    repaired = repair_residual_text_layer(output, source, detections, policy=Policy())
    assert repaired == 1
    result = verify_pdf_redaction(output, source, detections, policy=Policy())
    assert result
    document = pymupdf.open(output)
    text = "\n".join(page.get_text() for page in document)
    document.close()
    assert "repair.synthetic@example.test" not in text
    assert "[EMAIL]" in text


def test_flattened_pdf_keeps_only_safe_searchable_text(tmp_path: Path):
    source = tmp_path / "already-redacted.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "[EMAIL]\nSkills: Python")
    document.save(source)
    document.close()

    flatten_pdf_with_safe_text_layer(source, "[EMAIL]\nSkills: Python")

    output = pymupdf.open(source)
    text = "\n".join(page.get_text() for page in output)
    output.close()
    assert "[EMAIL]" in text
    assert "Skills: Python" in text


def test_multiline_name_keeps_the_adjacent_job_title(tmp_path: Path):
    source = tmp_path / "multiline-name.pdf"
    destination = tmp_path / "safe.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "SYNTHETIC PERSON\nLASTNAME\nMANUAL TESTER\nSkills: Python")
    document.save(source)
    document.close()

    create_anonymized_pdf(source, destination, Policy(), tmp_path)

    output = pymupdf.open(destination)
    text = "\n".join(page.get_text() for page in output)
    output.close()
    assert "SYNTHETIC PERSON" not in text
    assert "LASTNAME" not in text
    assert "MANUAL TESTER" in text


def _synthetic_scan(path: Path):
    """Create an image-only PDF; the test never contains personal data."""
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (612, 792), "white")
    ImageDraw.Draw(image).text((72, 72), "Email: scan.synthetic@example.test", fill="black")
    png = path.with_suffix(".png")
    image.save(png)
    document = pymupdf.open()
    page = document.new_page(width=612, height=792)
    page.insert_image(page.rect, filename=png)
    document.save(path)
    document.close()


def _scan_ocr_result() -> OcrResult:
    # PDF pages are rendered at 2x before OCR, so these coordinates map to a
    # redaction rectangle around the image text at roughly (72, 72).
    words = (
        OcrWord("Email:", 144, 144, 70, 24, 0.99, (1, 1, 1)),
        OcrWord("scan.synthetic@example.test", 220, 144, 270, 24, 0.99, (1, 1, 1)),
    )
    return OcrResult(
        text="Email: scan.synthetic@example.test", quality=0.99, word_count=2, words=words
    )


def test_scan_pdf_with_high_ocr_confidence_auto_approves(tmp_path: Path, monkeypatch):
    source = tmp_path / "scan.pdf"
    destination = tmp_path / "safe.pdf"
    _synthetic_scan(source)
    monkeypatch.setattr("anonymize.extractors.pdf.run_local_ocr", lambda *_args: _scan_ocr_result())

    result = create_anonymized_pdf(source, destination, Policy(), tmp_path)

    assert destination.exists()
    assert result.redacted_regions >= 1


def test_scan_pdf_below_threshold_requires_manual_review(tmp_path: Path, monkeypatch):
    source = tmp_path / "scan.pdf"
    _synthetic_scan(source)
    below_threshold = OcrResult(
        text="Email: scan.synthetic@example.test",
        quality=0.75,
        word_count=2,
        words=tuple(
            OcrWord(word.text, word.left, word.top, word.width, word.height, 0.75, word.line_key)
            for word in _scan_ocr_result().words
        ),
    )
    monkeypatch.setattr("anonymize.extractors.pdf.run_local_ocr", lambda *_args: below_threshold)

    with pytest.raises(PdfRedactionError, match="PDF_SCAN_MANUAL_REVIEW_REQUIRED"):
        create_anonymized_pdf(source, tmp_path / "safe.pdf", Policy(), tmp_path)


def test_reviewed_scan_pdf_redacts_ocr_coordinates(tmp_path: Path, monkeypatch):
    source = tmp_path / "scan.pdf"
    destination = tmp_path / "safe.pdf"
    _synthetic_scan(source)
    monkeypatch.setattr("anonymize.extractors.pdf.run_local_ocr", lambda *_args: _scan_ocr_result())

    result = create_anonymized_pdf(
        source,
        destination,
        Policy(),
        tmp_path,
        manual_review_completed=True,
    )

    assert destination.exists()
    assert result.redacted_regions >= 1
    # Image-only source has no searchable text layer; render to ensure the
    # redaction annotation was permanently applied to the scan image.
    output = pymupdf.open(destination)
    rendered = output[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
    output.close()
    # The redacted line is filled white, unlike the black synthetic OCR text.
    assert rendered.samples[144 * rendered.stride + 144 * 3] > 230


def test_scan_pdf_with_low_ocr_confidence_is_not_exported(tmp_path: Path, monkeypatch):
    source = tmp_path / "scan.pdf"
    _synthetic_scan(source)
    low_confidence = OcrResult(
        text="Email: scan.synthetic@example.test",
        quality=0.40,
        word_count=2,
        words=tuple(
            OcrWord(word.text, word.left, word.top, word.width, word.height, 0.40, word.line_key)
            for word in _scan_ocr_result().words
        ),
    )
    monkeypatch.setattr("anonymize.extractors.pdf.run_local_ocr", lambda *_args: low_confidence)

    with pytest.raises(PdfRedactionError, match="OCR_CONFIDENCE_TOO_LOW"):
        create_anonymized_pdf(
            source,
            tmp_path / "safe.pdf",
            Policy(),
            tmp_path,
            manual_review_completed=True,
        )


def test_verification_allows_an_identical_city_value_in_work_history(tmp_path: Path):
    output = tmp_path / "output.pdf"
    document = pymupdf.open()
    page = document.new_page()
    # The output retains only the non-sensitive work-history occurrence.
    page.insert_text((72, 72), "Experience: Example Company - Example City, Test Country")
    document.save(output)
    document.close()

    source = "Example City, Test Country\nExperience: Example Company - Example City, Test Country"
    detection = Detection(
        start=0,
        end=len("Example City, Test Country"),
        entity_type="EXACT_ADDRESS",
        confidence=0.82,
        source="header_city",
    )
    assert verify_pdf_redaction(output, source, [detection])


def test_text_pdf_with_social_handle_is_redacted(tmp_path: Path):
    source = tmp_path / "social.pdf"
    destination = tmp_path / "safe.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "Email: test.dev@example.test\n"
        "GitHub: synthetic-coder\n"
        "LinkedIn: in/synthetic-profile\n"
        "Skills: Python, Git",
    )
    document.save(source)
    document.close()

    result = create_anonymized_pdf(source, destination, Policy(), tmp_path)

    assert destination.exists()
    assert result.redacted_regions >= 3
    output = pymupdf.open(destination)
    text = "\n".join(p.get_text() for p in output)
    output.close()
    assert "synthetic-coder" not in text
    assert "in/synthetic-profile" not in text
    assert "[PROFILE_URL]" in text
    assert "Skills: Python, Git" in text


def test_text_pdf_with_client_and_codename_is_redacted(tmp_path: Path):
    source = tmp_path / "project.pdf"
    destination = tmp_path / "safe.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "Email: tester@example.test\n"
        "Project Codename: Phoenix\n"
        "Client: Techcombank\n"
        "Project: E-commerce Website\n"
        "Skills: Python, Docker",
    )
    document.save(source)
    document.close()

    result = create_anonymized_pdf(source, destination, Policy(), tmp_path)

    assert destination.exists()
    assert result.redacted_regions >= 3
    output = pymupdf.open(destination)
    text = "\n".join(p.get_text() for p in output)
    output.close()
    assert "Phoenix" not in text
    assert "Techcombank" not in text
    assert "[CODENAME]" in text
    assert "[CLIENT]" in text
    # Generic project description is preserved for scoring
    assert "E-commerce Website" in text
    assert "Skills: Python, Docker" in text


def test_text_pdf_with_company_name_is_redacted(tmp_path: Path):
    source = tmp_path / "company.pdf"
    destination = tmp_path / "safe.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "Email: tester@example.test\n"
        "Company: Acme Software Corp\n"
        "Role: Senior QA Engineer\n"
        "Skills: Python, Selenium",
    )
    document.save(source)
    document.close()

    result = create_anonymized_pdf(source, destination, Policy(), tmp_path)

    assert destination.exists()
    assert result.redacted_regions >= 2
    output = pymupdf.open(destination)
    text = "\n".join(p.get_text() for p in output)
    output.close()
    assert "Acme Software Corp" not in text
    assert "[ORGANIZATION]" in text
    assert "Senior QA Engineer" in text
    assert "Skills: Python, Selenium" in text


def test_text_pdf_preserves_publication_and_award_while_redacting_direct_pii(tmp_path: Path):
    source = tmp_path / "academic.pdf"
    destination = tmp_path / "safe.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "Email: researcher@example.test\n"
        "Paper: Privacy-Preserving Neural Networks\n"
        "Award: Valedictorian of Class 2023\n"
        "Role: First Author\n"
        "Skills: Python, PyTorch",
    )
    document.save(source)
    document.close()

    result = create_anonymized_pdf(source, destination, Policy(), tmp_path)

    assert destination.exists()
    assert result.redacted_regions >= 1
    output = pymupdf.open(destination)
    text = "\n".join(p.get_text() for p in output)
    output.close()
    assert "researcher@example.test" not in text
    assert "[EMAIL]" in text
    assert "Privacy-Preserving Neural Networks" in text
    assert "Valedictorian of Class 2023" in text
    assert "First Author" in text
    assert "Skills: Python, PyTorch" in text


def test_text_pdf_with_school_is_redacted(tmp_path: Path):
    source = tmp_path / "school.pdf"
    destination = tmp_path / "safe.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "Email: student@example.test\n"
        "Education\n"
        "School: Stanford University\n"
        "Degree: Bachelor of Computer Science\n"
        "Skills: Python, SQL",
    )
    document.save(source)
    document.close()

    result = create_anonymized_pdf(source, destination, Policy(), tmp_path)

    assert destination.exists()
    assert result.redacted_regions >= 2
    output = pymupdf.open(destination)
    text = "\n".join(p.get_text() for p in output)
    output.close()
    assert "Stanford University" not in text
    assert "[SCHOOL]" in text
    assert "Bachelor of Computer Science" in text
    assert "Skills: Python, SQL" in text


def test_pdf_metadata_is_sanitized_to_prevent_author_name_leak(tmp_path: Path):
    source = tmp_path / "metadata_cv.pdf"
    destination = tmp_path / "safe.pdf"
    document = pymupdf.open()
    document.set_metadata({
        "author": "Nguyen Van A",
        "title": "CV Nguyen Van A - Software Engineer",
        "subject": "Confidential CV",
    })
    page = document.new_page()
    page.insert_text((72, 72), "Email: candidate@example.test\nSkills: Python")
    document.save(source)
    document.close()

    create_anonymized_pdf(source, destination, Policy(), tmp_path)

    output = pymupdf.open(destination)
    meta = output.metadata
    output.close()
    assert meta["author"] == "Anonymized"
    assert "Nguyen Van A" not in meta["author"]
    assert "Nguyen Van A" not in meta["title"]
    assert meta["subject"] == ""


def test_detect_faces_on_page_returns_list_safely():
    from anonymize.redaction import _detect_faces_on_page
    doc = pymupdf.open()
    page = doc.new_page()
    rects = _detect_faces_on_page(page)
    assert isinstance(rects, list)
    doc.close()

def test_pdf_with_trailing_blank_page_is_redacted_successfully(tmp_path: Path):
    source = tmp_path / "trailing_blank.pdf"
    destination = tmp_path / "safe.pdf"
    document = pymupdf.open()
    page1 = document.new_page()
    page1.insert_text((72, 72), "Email: candidate@example.test\nSkills: Python")
    # Empty page 2
    document.new_page()
    document.save(source)
    document.close()

    result = create_anonymized_pdf(source, destination, Policy(), tmp_path)
    assert destination.is_file()
    assert result.redacted_regions >= 1
    output = pymupdf.open(destination)
    assert len(output) == 2
    output.close()

