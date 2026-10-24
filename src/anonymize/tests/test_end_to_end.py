from pathlib import Path
import json
import jsonschema
import uuid
from cv_privacy_processor.cli import _write_output
from cv_privacy_processor.cli import main
from cv_privacy_processor.models import CVOutput, Processing, Status
from cv_privacy_processor.pipeline import process_file
from cv_privacy_processor.pipeline import create_protected_review
from cv_privacy_processor.policy import Policy


def test_invalid_input_never_creates_output(tmp_path: Path):
    bad = tmp_path / "suspect.pdf"
    bad.write_bytes(b"not a pdf")
    try:
        process_file(bad, Policy(), tmp_path)
    except Exception as exc:
        assert getattr(exc, "code", None) == "SIGNATURE_MISMATCH"
    else:
        raise AssertionError("invalid input must fail closed")


def test_review_audit_json_omits_cv_and_matches_schema(tmp_path: Path):
    output = CVOutput(document_id=uuid.uuid4(), processing=Processing(status=Status.REVIEW_REQUIRED, source_format="pdf", risk_flags=["UNCERTAIN_DOCUMENT_LAYOUT"]))
    _write_output(output, tmp_path)
    payload = json.loads(next(tmp_path.glob("*.json")).read_text(encoding="utf-8"))
    assert "cv" not in payload
    schema = json.loads((Path(__file__).parents[1] / "schemas" / "cv_output.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(payload, schema)


def test_protected_review_contains_only_redacted_synthetic_text(tmp_path: Path):
    import pymupdf
    source = tmp_path / "synthetic.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "Name: John Smith\nEmail: john.synthetic@example.test\nSkills: Python")
    document.save(source)
    document.close()
    artifact = create_protected_review(source, Policy(), tmp_path)
    serialized = artifact.model_dump_json()
    assert "John Smith" not in serialized
    assert "john.synthetic@example.test" not in serialized
    assert "[FULL_NAME]" in artifact.review.redacted_text
    assert artifact.review.redacted_blocks
    assert artifact.review.redacted_blocks[0].band == 1
    assert artifact.review.redacted_blocks[0].reading_order >= 0
    assert all("John Smith" not in block.text for block in artifact.review.redacted_blocks)
    assert all("john.synthetic@example.test" not in block.text for block in artifact.review.redacted_blocks)
    assert artifact.processing.status.value == "review_required"


def test_cli_missing_input_returns_safe_error(tmp_path: Path, capsys):
    assert main(["process", "--input", str(tmp_path / "missing"), "--output", str(tmp_path / "out")]) == 1
    assert "INPUT_NOT_FOUND" in capsys.readouterr().err


def test_quick_anonymize_resolves_pdf_name_from_private_inputs(tmp_path: Path, monkeypatch, capsys):
    import pymupdf

    input_dir = tmp_path / "private_inputs"
    input_dir.mkdir()
    source = input_dir / "synthetic_cv.PDF"
    document = pymupdf.open()
    document.new_page().insert_text((72, 72), "Email: synthetic@example.test")
    document.save(source)
    document.close()
    monkeypatch.chdir(tmp_path)

    assert main(["anonymize", "synthetic_cv"]) == 0
    assert "anonymized_pdf_created=1" in capsys.readouterr().out
    assert list((tmp_path / "private_outputs").glob("*.pdf"))
    mapping_csv = tmp_path / "mapping.csv"
    assert mapping_csv.is_file()
    content = mapping_csv.read_text(encoding="utf-8-sig")
    assert "synthetic_cv.PDF" in content
    assert "anonymized_file,original_file" in content


def test_quick_anonymize_resolves_docx_from_private_inputs(tmp_path: Path, monkeypatch, capsys):
    import docx
    import pymupdf

    input_dir = tmp_path / "private_inputs"
    input_dir.mkdir()
    source = input_dir / "candidate_cv.docx"

    doc = docx.Document()
    doc.add_heading("Nguyen Van A - Software Engineer", 0)
    doc.add_paragraph("Email: candidate@example.test | Phone: 0912345678")
    doc.save(source)

    monkeypatch.chdir(tmp_path)

    assert main(["anonymize", "candidate_cv"]) == 0
    assert "anonymized_pdf_created=1" in capsys.readouterr().out
    outputs = list((tmp_path / "private_outputs").glob("*.pdf"))
    assert len(outputs) == 1

    mapping_csv = tmp_path / "mapping.csv"
    assert mapping_csv.is_file()
    content = mapping_csv.read_text(encoding="utf-8-sig")
    assert "candidate_cv.docx" in content

    redacted_pdf = pymupdf.open(outputs[0])
    text = redacted_pdf[0].get_text()
    redacted_pdf.close()
    assert "candidate@example.test" not in text


def test_review_command_defaults_to_private_reviews_directory(tmp_path: Path, monkeypatch, capsys):
    import pymupdf

    source = tmp_path / "uncertain_cv.pdf"
    document = pymupdf.open()
    document.new_page().insert_text((72, 72), "Email: test@example.com\nSkills: Python")
    document.save(source)
    document.close()

    monkeypatch.chdir(tmp_path)
    assert main(["review", "--input", str(source)]) == 0
    assert "review_created=1" in capsys.readouterr().out
    review_dir = tmp_path / "private_reviews"
    assert review_dir.is_dir()
    review_files = list(review_dir.glob("*.review.json"))
    assert len(review_files) == 1
    copied_sources = list(review_dir.glob("*_uncertain_cv.pdf"))
    assert len(copied_sources) == 1


def test_quick_anonymize_resolves_png_from_private_inputs(tmp_path: Path, monkeypatch, capsys):
    from PIL import Image
    from cv_privacy_processor.extractors.ocr import OcrResult, OcrWord

    input_dir = tmp_path / "private_inputs"
    input_dir.mkdir()
    source = input_dir / "candidate_img.png"
    img = Image.new("RGB", (600, 800), color="white")
    img.save(source)

    words = (
        OcrWord("Email:", 100, 100, 50, 20, 0.99, (1, 1, 1)),
        OcrWord("candidate@example.test", 160, 100, 200, 20, 0.99, (1, 1, 1)),
    )
    monkeypatch.setattr(
        "cv_privacy_processor.extractors.pdf.run_local_ocr",
        lambda *_args: OcrResult(text="Email: candidate@example.test", quality=0.99, word_count=2, words=words),
    )

    monkeypatch.chdir(tmp_path)
    assert main(["anonymize", "candidate_img", "--manual-review-completed"]) == 0
    assert "anonymized_pdf_created=1" in capsys.readouterr().out
    outputs = list((tmp_path / "private_outputs").glob("*.pdf"))
    assert len(outputs) == 1

    mapping_csv = tmp_path / "mapping.csv"
    assert mapping_csv.is_file()
    content = mapping_csv.read_text(encoding="utf-8-sig")
    assert "candidate_img.png" in content



