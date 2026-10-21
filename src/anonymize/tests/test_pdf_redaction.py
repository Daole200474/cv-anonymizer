from pathlib import Path

import pymupdf

from cv_privacy_processor.pipeline import create_anonymized_pdf
from cv_privacy_processor.policy import Policy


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

    result = create_anonymized_pdf(source, destination, Policy(require_ner_for_auto_approval=False), tmp_path)

    assert destination.exists()
    assert result.redacted_regions >= 4
    output = pymupdf.open(destination)
    text = "\n".join(page.get_text() for page in output)
    output.close()
    assert "Jane Synthetic" not in text
    assert "901 234 567" not in text
    assert "0123 456 789 01" not in text
    assert "[FULL_NAME]" in text and "[EMAIL]" in text and "[PHONE]" in text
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

    result = create_anonymized_pdf(source, destination, Policy(require_ner_for_auto_approval=False), tmp_path)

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

    result = create_anonymized_pdf(source, destination, Policy(require_ner_for_auto_approval=False), tmp_path)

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

    result = create_anonymized_pdf(source, destination, Policy(require_ner_for_auto_approval=False), tmp_path)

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

    result = create_anonymized_pdf(source, destination, Policy(require_ner_for_auto_approval=False), tmp_path)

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

    result = create_anonymized_pdf(source, destination, Policy(require_ner_for_auto_approval=False), tmp_path)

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

    result = create_anonymized_pdf(source, destination, Policy(require_ner_for_auto_approval=False), tmp_path)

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

    create_anonymized_pdf(source, destination, Policy(require_ner_for_auto_approval=False), tmp_path)

    output = pymupdf.open(destination)
    text = "\n".join(page.get_text() for page in output)
    output.close()
    assert "[DATE_OF_BIRTH]" in text
    assert "[GENDER]" in text
    assert "[ADDRESS]" in text


def test_multiline_name_keeps_the_adjacent_job_title(tmp_path: Path):
    source = tmp_path / "multiline-name.pdf"
    destination = tmp_path / "safe.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "SYNTHETIC PERSON\nLASTNAME\nMANUAL TESTER\nSkills: Python")
    document.save(source)
    document.close()

    create_anonymized_pdf(source, destination, Policy(require_ner_for_auto_approval=False), tmp_path)

    output = pymupdf.open(destination)
    text = "\n".join(page.get_text() for page in output)
    output.close()
    assert "SYNTHETIC PERSON" not in text
    assert "LASTNAME" not in text
    assert "MANUAL TESTER" in text
