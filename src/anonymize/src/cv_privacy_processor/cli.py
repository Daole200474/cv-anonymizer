from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
import sys

from .intake import IntakeError
from .models import Status
from .pdf_redaction import PdfRedactionError
from .pipeline import create_anonymized_pdf, create_protected_review, process_file
from .policy import load_policy
from .review import write_review_artifact


def _write_output(result, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    (output / f"{result.document_id}.json").write_text(result.model_dump_json(indent=2, exclude_none=True), encoding="utf-8")


def _save_review_artifact(source: Path, policy, document_id=None) -> Path | None:
    """Save flagged unusual/uncertain CV and its audit artifact to private_reviews."""
    try:
        review_dir = Path("private_reviews")
        review_dir.mkdir(parents=True, exist_ok=True)
        artifact = create_protected_review(source, policy, allowed_root=source.parent)
        artifact_file = write_review_artifact(artifact, review_dir)
        dest_copy = review_dir / f"{artifact.document_id}_{source.name}"
        if not dest_copy.exists():
            import shutil
            shutil.copy2(source, dest_copy)
        return artifact_file
    except Exception:
        return None


def _resolve_mapping_file() -> Path:
    if Path("private_inputs").is_dir() or Path("mapping.csv").is_file():
        return Path("mapping.csv")
    anonymize_dir = Path("src/anonymize")
    if anonymize_dir.is_dir():
        return anonymize_dir / "mapping.csv"
    return Path(__file__).resolve().parents[2] / "mapping.csv"


def _record_mapping(source_file: Path, anonymized_file: Path, document_id) -> None:
    import csv
    from datetime import datetime

    mapping_path = _resolve_mapping_file()
    file_exists = mapping_path.is_file()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        with mapping_path.open("a", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            if not file_exists or mapping_path.stat().st_size == 0:
                writer.writerow(["anonymized_file", "original_file", "document_id", "timestamp"])
            writer.writerow([anonymized_file.name, source_file.name, str(document_id), now_str])
    except OSError:
        pass


def process_command(args: argparse.Namespace) -> int:
    source, output = Path(args.input), Path(args.output)
    policy = load_policy(Path(args.policy) if args.policy else None)
    if not source.exists() or (not source.is_file() and not source.is_dir()):
        print("processing_error=INPUT_NOT_FOUND", file=sys.stderr)
        return 1
    files = [source] if source.is_file() else [item for item in source.iterdir() if item.is_file()]
    counts: Counter[str] = Counter()
    for item in files:
        try:
            result = process_file(item, policy, allowed_root=source.parent if source.is_file() else source)
            _write_output(result, output)
            _record_mapping(item, output / f"{result.document_id}.json", result.document_id)
            counts[result.processing.status.value] += 1
            if result.processing.status == Status.REVIEW_REQUIRED:
                _save_review_artifact(item, policy, result.document_id)
        except IntakeError as exc:
            counts["errors"] += 1
            print(f"processing_error={exc.code}", file=sys.stderr)
    print(" ".join(f"{key}={counts[key]}" for key in ("approved", "review_required", "blocked", "errors")))
    return 1 if counts["errors"] or counts["blocked"] else 0


def validate_command(args: argparse.Namespace) -> int:
    try:
        from .models import CVOutput
        CVOutput.model_validate(json.loads(Path(args.input).read_text(encoding="utf-8")))
    except Exception:
        print("validation_error=INVALID_OUTPUT", file=sys.stderr)
        return 1
    return 0


def review_command(args: argparse.Namespace) -> int:
    try:
        source = Path(args.input)
        policy = load_policy(Path(args.policy) if args.policy else None)
        out_dir = Path(args.output) if args.output else Path("private_reviews")
        artifact = create_protected_review(source, policy, allowed_root=source.parent)
        write_review_artifact(artifact, out_dir)
        dest_copy = out_dir / f"{artifact.document_id}_{source.name}"
        if not dest_copy.exists():
            import shutil
            shutil.copy2(source, dest_copy)
    except IntakeError as exc:
        print(f"review_error={exc.code}", file=sys.stderr)
        return 1
    print(f"review_created=1 status={artifact.processing.status.value}")
    return 0 if artifact.processing.status != Status.BLOCKED else 1


def anonymize_pdf_command(args: argparse.Namespace) -> int:
    source, output = Path(args.input), Path(args.output)
    policy = load_policy(Path(args.policy) if args.policy else None)
    if not source.is_file():
        print("anonymize_error=INPUT_NOT_FOUND", file=sys.stderr)
        return 1
    temp_dir_to_clean: Path | None = None
    try:
        from .intake import inspect_file
        intake = inspect_file(source, policy, source.parent)
        pdf_source = source
        if intake.source_format == "docx":
            import tempfile
            from .docx_converter import convert_docx_to_pdf
            temp_dir = Path(tempfile.mkdtemp(prefix="cv_docx_"))
            temp_pdf = temp_dir / f"{source.stem}.pdf"
            convert_docx_to_pdf(source, temp_pdf)
            pdf_source = temp_pdf
            temp_dir_to_clean = temp_dir
        elif intake.source_format in {"png", "jpg", "jpeg"}:
            import tempfile
            import pymupdf
            temp_dir = Path(tempfile.mkdtemp(prefix="cv_img_"))
            temp_pdf = temp_dir / f"{source.stem}.pdf"
            img_doc = pymupdf.open(source)
            pdf_bytes = img_doc.convert_to_pdf()
            img_doc.close()
            temp_pdf.write_bytes(pdf_bytes)
            pdf_source = temp_pdf
            temp_dir_to_clean = temp_dir
        elif intake.source_format != "pdf":
            raise PdfRedactionError("PDF_DOCX_OR_IMAGE_INPUT_REQUIRED")

        out_file = output / f"{intake.document_id}.pdf"
        result = create_anonymized_pdf(
            pdf_source,
            out_file,
            policy,
            allowed_root=pdf_source.parent,
            manual_review_completed=getattr(args, "manual_review_completed", False),
        )
        _record_mapping(source, out_file, intake.document_id)
    except (IntakeError, PdfRedactionError, Exception) as exc:
        if isinstance(exc, PdfRedactionError) and "REVIEW" in str(exc):
            _save_review_artifact(source, policy)
        print(f"anonymize_error={exc}", file=sys.stderr)
        return 1
    finally:
        if temp_dir_to_clean and temp_dir_to_clean.exists():
            import shutil
            shutil.rmtree(temp_dir_to_clean, ignore_errors=True)
    print(f"anonymized_pdf_created=1 redacted_regions={result.redacted_regions} fallback_regions={result.fallback_regions} embedded_images_redacted={result.embedded_images_redacted}")
    return 0


def _resolve_private_dirs() -> tuple[Path, Path]:
    candidates = [
        (Path("private_inputs"), Path("private_outputs")),
        (Path("src/anonymize/private_inputs"), Path("src/anonymize/private_outputs")),
    ]
    for in_dir, out_dir in candidates:
        if in_dir.is_dir() and any(
            item.is_file() and item.suffix.lower() in {".pdf", ".docx", ".png", ".jpg", ".jpeg"}
            for item in in_dir.iterdir()
        ):
            return in_dir, out_dir
    for in_dir, out_dir in candidates:
        if in_dir.is_dir():
            return in_dir, out_dir
    return Path("private_inputs"), Path("private_outputs")


def quick_anonymize_command(args: argparse.Namespace) -> int:
    requested = Path(args.filename)
    allowed_exts = {"", ".pdf", ".docx", ".png", ".jpg", ".jpeg"}
    if requested.is_absolute() or requested.parent != Path(".") or requested.suffix.lower() not in allowed_exts:
        print("anonymize_error=SHORTCUT_FILENAME_REQUIRED", file=sys.stderr)
        return 1
    input_dir, output_dir = _resolve_private_dirs()
    if not input_dir.is_dir():
        print("anonymize_error=INPUT_NOT_FOUND", file=sys.stderr)
        return 1
    matches = [
        item for item in input_dir.iterdir()
        if item.is_file() and item.suffix.lower() in {".pdf", ".docx", ".png", ".jpg", ".jpeg"} and item.stem.casefold() == requested.stem.casefold()
    ]
    if len(matches) != 1:
        print("anonymize_error=INPUT_NOT_FOUND" if not matches else "anonymize_error=AMBIGUOUS_INPUT_FILENAME", file=sys.stderr)
        return 1
    return anonymize_pdf_command(
        argparse.Namespace(
            input=str(matches[0]), output=str(output_dir), policy=args.policy,
            manual_review_completed=True,
        )
    )


def anonymize_all_command(args: argparse.Namespace) -> int:
    input_dir, output_dir = _resolve_private_dirs()
    if not input_dir.is_dir():
        print("anonymize_error=PRIVATE_INPUTS_DIRECTORY_REQUIRED", file=sys.stderr)
        return 1
    counts: Counter[str] = Counter()
    sources = [
        item for item in input_dir.iterdir()
        if item.is_file() and item.suffix.lower() in {".pdf", ".docx", ".png", ".jpg", ".jpeg"}
    ]
    for source in sorted(sources, key=lambda item: item.name.casefold()):
        code = anonymize_pdf_command(
            argparse.Namespace(
                input=str(source), output=str(output_dir), policy=args.policy,
                manual_review_completed=True,
            )
        )
        counts["created" if code == 0 else "errors"] += 1
    print(f"anonymized_pdfs_created={counts['created']} errors={counts['errors']}")
    return 1 if counts["errors"] else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cv-anonymize")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, func in (("process", process_command), ("anonymize-pdf", anonymize_pdf_command)):
        command = sub.add_parser(name)
        command.add_argument("--input", required=True)
        command.add_argument("--output", required=True)
        command.add_argument("--policy")
        if name == "anonymize-pdf":
            command.add_argument("--manual-review-completed", action="store_true")
        command.set_defaults(func=func)
    review_parser = sub.add_parser("review", help="Generate reviewer checklist artifact in private_reviews")
    review_parser.add_argument("--input", required=True)
    review_parser.add_argument("--output", default="private_reviews", help="Directory for review artifacts (default: private_reviews)")
    review_parser.add_argument("--policy")
    review_parser.set_defaults(func=review_command)
    validate = sub.add_parser("validate")
    validate.add_argument("--input", required=True)
    validate.set_defaults(func=validate_command)
    quick = sub.add_parser("anonymize", help="Redact one PDF/DOCX from private_inputs by filename")
    quick.add_argument("filename")
    quick.add_argument("--policy")
    quick.add_argument("--manual-review-completed", action="store_true")
    quick.set_defaults(func=quick_anonymize_command)
    batch = sub.add_parser("anonymize-all", help="Redact all PDFs and DOCX in private_inputs")
    batch.add_argument("--policy")
    batch.add_argument("--manual-review-completed", action="store_true")
    batch.set_defaults(func=anonymize_all_command)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
