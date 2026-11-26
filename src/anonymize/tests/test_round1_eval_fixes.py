from __future__ import annotations

from anonymize.detectors import (
    ContextDetector,
    EducationDetector,
    HeaderContactDetector,
    HeaderLayoutContactDetector,
    HeaderLayoutNameDetector,
    OrganizationDetector,
    ReferenceDetector,
    RegexDetector,
    VietnameseNameDetector,
)
from anonymize.models import ExtractedBlock
from anonymize.normalize import normalize_text
from anonymize.redaction import redact


def test_context_detector_ignores_single_char_and_placeholder_address():
    text = "Address: [ADDRESS]\nAddress: ,\nAddress: -\nGitHub: profile"
    dets = ContextDetector().detect(text)
    assert dets == []


def test_reference_person_heading_redacts_full_name_including_short_surname():
    text = "Reference Person\nDo Minh Trien\nQC Lead - Acme Corp\n"
    dets = ReferenceDetector().detect(text)
    redacted, _ = redact(text, dets)
    assert "Do Minh Trien" not in redacted
    assert "[FULL_NAME]" in redacted


def test_organization_detector_never_carves_up_email_and_regex_catches_partial_email():
    text = "Contact: sample.user@fpt.com.vn and legacy.user@f[ORGANIZATION]"
    dets = RegexDetector().detect(text) + OrganizationDetector().detect(text)
    redacted, _ = redact(text, dets)
    assert "sample.user" not in redacted
    assert "legacy.user" not in redacted
    assert "@f[ORGANIZATION]" not in redacted
    assert redacted.count("[EMAIL]") == 2


def test_education_detector_redacts_unaccented_vietnamese_school_names():
    text = "EDUCATION\nHOC VIEN KY THUAT MAT MA\nFPT Polytechnic\nINFORMATION SECURITY\n2021 - 2025\nGPA : 3.2"
    dets = EducationDetector().detect(text)
    redacted, _ = redact(text, dets)
    assert "HOC VIEN KY THUAT MAT MA" not in redacted
    assert "FPT Polytechnic" not in redacted
    assert "[SCHOOL]" in redacted
    assert "INFORMATION SECURITY" in redacted
    assert "GPA : 3.2" in redacted


def test_organization_detector_redacts_standalone_ltd_and_expanded_tech_companies():
    text = "Work Experience\nSenior QA - Example Software Ltd.\nBackend Engineer - Orient Software"
    dets = OrganizationDetector().detect(text)
    redacted, _ = redact(text, dets)
    assert "Example Software Ltd." not in redacted
    assert "Orient Software" not in redacted
    assert "Senior QA" in redacted
    assert "Backend Engineer" in redacted


def test_global_school_acronym_redacted_outside_education_section():
    text = "PROJECTS\nBuilt a campus attendance portal for HCMUS students using Python and React."
    dets = EducationDetector().detect(text)
    redacted, _ = redact(text, dets)
    assert "HCMUS" not in redacted
    assert "[SCHOOL]" in redacted
    assert "Python" in redacted and "React" in redacted


def test_pdf_clickable_github_handle_hyperlink_is_redacted_and_deleted(tmp_path):
    import pymupdf
    from anonymize.pipeline import create_anonymized_pdf
    from anonymize.policy import load_policy

    src = tmp_path / "synthetic_link.pdf"
    dst = tmp_path / "synthetic_link_out.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 80), "Synthetic Candidate\nSoftware Engineer")
    rect = pymupdf.Rect(72, 105, 185, 125)
    page.insert_text((74, 120), "samplehandle99")
    page.insert_link({"kind": pymupdf.LINK_URI, "from": rect, "uri": "https://github.com/samplehandle99"})
    doc.save(src)
    doc.close()

    create_anonymized_pdf(src, dst, load_policy(), allowed_root=tmp_path, manual_review_completed=True)
    out = pymupdf.open(dst)
    try:
        out_text = out[0].get_text()
        assert "samplehandle99" not in out_text
        assert "[PROFILE_URL]" in out_text
        assert out[0].get_links() == []
    finally:
        out.close()


def test_two_line_dob_with_ordinal_day_and_layout_column_interleaving():
    text = "Date of birth :\nJuly 7th , 2003\nPhone: 0912345678"
    dets = ContextDetector().detect(text) + RegexDetector().detect(text)
    redacted, _ = redact(text, dets)
    assert "July 7th , 2003" not in redacted
    assert "[DOB]" in redacted

    # Multi-column layout interleaving: Date of birth block above date block in left sidebar
    b_label = ExtractedBlock(
        page=1, block_type="text", text="Date of birth :", extraction_method="pdf_text",
        source_region=(21.0, 306.0, 100.0, 318.0), page_height=842.0, reading_order=13,
    )
    b_other = ExtractedBlock(
        page=1, block_type="text", text="June 2024 - Oct 2024: Internship at SampleSoft JSC as a frontend developer",
        extraction_method="pdf_text", source_region=(190.0, 318.0, 570.0, 360.0), page_height=842.0, reading_order=14,
    )
    b_val = ExtractedBlock(
        page=1, block_type="text", text="July 7th , 2003", extraction_method="pdf_text",
        source_region=(21.0, 326.0, 91.0, 338.0), page_height=842.0, reading_order=15,
    )
    combined = f"{b_label.text}\n{b_other.text}\n{b_val.text}"
    ranges = [
        (b_label, 0, len(b_label.text)),
        (b_other, len(b_label.text) + 1, len(b_label.text) + 1 + len(b_other.text)),
        (b_val, len(b_label.text) + 1 + len(b_other.text) + 1, len(combined)),
    ]
    layout_dets = HeaderLayoutContactDetector().detect_ranges(ranges) + OrganizationDetector().detect(combined)
    redacted_cols, _ = redact(combined, layout_dets)
    assert "July 7th , 2003" not in redacted_cols
    assert "SampleSoft JSC" not in redacted_cols
    assert "[DOB]" in redacted_cols
    assert "[ORGANIZATION]" in redacted_cols


def test_single_word_display_name_and_self_intro_name_and_letter_spaced_name():
    # 1. Single large-font given name in header + self-intro in summary
    b_given = ExtractedBlock(
        page=1, block_type="text", text="Linh", extraction_method="pdf_text",
        source_region=(48.0, 58.0, 138.0, 105.0), page_height=842.0, font_size=26.0, reading_order=1,
    )
    b_about = ExtractedBlock(
        page=1, block_type="text",
        text="About\nMy name is Linh, a highly motivated software developer. I am passionate about React.",
        extraction_method="pdf_text", source_region=(48.0, 180.0, 540.0, 250.0), page_height=842.0, font_size=11.0, reading_order=2,
    )
    txt = f"{b_given.text}\n{b_about.text}"
    ranges = [(b_given, 0, len(b_given.text)), (b_about, len(b_given.text) + 1, len(txt))]
    dets = HeaderLayoutNameDetector().detect_ranges(ranges) + ContextDetector().detect(txt)
    redacted, _ = redact(txt, dets)
    assert "Linh" not in redacted
    assert "I am passionate about React." in redacted

    # 2. Wrapped 1-word given name below [FULL_NAME] before role
    wrapped = "[FULL_NAME]\nThịnh\nFull-stack Developer\nSummary"
    dets_w = HeaderContactDetector().detect(wrapped)
    redacted_w, _ = redact(wrapped, dets_w)
    assert "Thịnh" not in redacted_w
    assert "Full-stack Developer" in redacted_w

    # 3. Decorative letter-spaced Vietnamese name
    spaced = normalize_text("V Ũ   V I Ế T   H O À N G\nA B O U T   M E")
    dets_s = VietnameseNameDetector().detect(spaced)
    redacted_s, _ = redact(spaced, dets_s)
    assert "HOÀNG" not in redacted_s
    assert "[FULL_NAME]" in redacted_s


def test_bku_acronym_github_io_gdrive_links_and_urban_districts_redacted():
    text = (
        "EDUCATION\n"
        "Bachelor of Computer Engineering (BKU)\n"
        "Demo: https://sampleuser99.github.io/NextjsProject/\n"
        "CV Docs: https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUvWxYz/view?usp=sharing\n"
        "Work: App Studio | Tan Binh District, TpHCM\n"
        "Payment: Integrated VNPay API and MoMo payment gateway\n"
    )
    dets = (
        EducationDetector().detect(text)
        + RegexDetector().detect(text)
        + HeaderContactDetector().detect(text)
        + OrganizationDetector().detect(text)
    )
    redacted, _ = redact(text, dets)
    assert "BKU" not in redacted
    assert "sampleuser99.github.io" not in redacted
    assert "drive.google.com/file/d" not in redacted
    assert "Tan Binh District" not in redacted
    assert "TpHCM" not in redacted
    # Payment gateway tech stack mentions must be preserved, not treated as employer
    assert "VNPay API" in redacted
    assert "MoMo payment gateway" in redacted


def test_batch2_edge_cases_docker_hub_cert_figma_possessive_org_and_wrapped_school():
    text = (
        "GitHub: sampledev | Docker Hub: hub.docker.com/u/sampledocker99\n"
        "Cert 1: https://coursera.org/share/c5f2c5adf5edb2417dcca48\n"
        "Cert 2: https://www.udemy.com/certificate/UC-12345678-abcd/\n"
        "Figma: https://www.figma.com/file/AbCdEf123456/sample-design?type=design\n"
        "EDUCATION\n"
        "UNIVERSITY OF TECHNOLOGY\n"
        "OF HO CHI MINH CITY\n"
        "of Danang\n"
        "EXPERIENCE\n"
        "Over 2 years of experience at Teknix Corporation building backend APIs.\n"
        "Worked with Ho Chi Minh City Development Joint Stock Commercial Bank.\n"
        "References\n"
        "Sotatek 's Test Leader\n"
        "- Leader team mobile of Corsiva Lab\n"
    )
    dets = (
        RegexDetector().detect(text)
        + ContextDetector().detect(text)
        + EducationDetector().detect(text)
        + OrganizationDetector().detect(text)
    )
    redacted, _ = redact(text, dets)
    assert "sampledocker99" not in redacted
    assert "coursera.org/share" not in redacted
    assert "udemy.com/certificate" not in redacted
    assert "figma.com/file" not in redacted
    assert "OF HO CHI MINH CITY" not in redacted
    assert "of Danang" not in redacted
    assert "Teknix Corporation" not in redacted
    assert "Ho Chi Minh City Development Joint Stock Commercial Bank" not in redacted
    assert "Sotatek" not in redacted
    assert "Corsiva Lab" not in redacted
    assert "Test Leader" in redacted
    assert "Leader team mobile" in redacted
