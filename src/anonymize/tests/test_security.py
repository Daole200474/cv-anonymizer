from pathlib import Path
import pytest
from cv_privacy_processor.intake import IntakeError, inspect_file
from cv_privacy_processor.policy import Policy


def test_extension_signature_mismatch_is_blocked(tmp_path: Path):
    file = tmp_path / "not_a_pdf.pdf"
    file.write_text("not a PDF", encoding="utf-8")
    with pytest.raises(IntakeError, match="SIGNATURE_MISMATCH"):
        inspect_file(file, Policy(), tmp_path)


def test_pdf_with_leading_whitespace_header_is_allowed(tmp_path: Path):
    file = tmp_path / "generated.pdf"
    file.write_bytes(b"\n%PDF-1.7\n")
    assert inspect_file(file, Policy(), tmp_path).source_format == "pdf"


def test_outside_allowed_root_is_blocked(tmp_path: Path):
    other = tmp_path.parent / "external.png"
    other.write_bytes(b"\x89PNG\r\n\x1a\n")
    with pytest.raises(IntakeError, match="INPUT_OUTSIDE_ALLOWED_ROOT"):
        inspect_file(other, Policy(), tmp_path)


def test_standalone_image_is_not_an_accepted_input(tmp_path: Path):
    file = tmp_path / "synthetic.png"
    file.write_bytes(b"\x89PNG\r\n\x1a\n")
    with pytest.raises(IntakeError, match="UNSUPPORTED_FORMAT"):
        inspect_file(file, Policy(), tmp_path)
