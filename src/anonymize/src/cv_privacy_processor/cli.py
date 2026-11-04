from __future__ import annotations

import argparse
import json
from collections import Counter
import os
from pathlib import Path
import sys

from .intake import IntakeError
from .models import Status
from .pdf_redaction import PdfRedactionError
from .pipeline import create_anonymized_pdf, create_protected_review, process_file
from .policy import load_policy
from .review import write_review_artifact

MAPPING_COLUMNS = ["anonymized_file", "original_file", "document_id", "timestamp"]


def _project_root() -> Path:
    """Return the repository root without relying on the current directory."""
    return Path(__file__).resolve().parents[4]


def _runtime_root() -> Path:
    """Return the local-only runtime directory shared by all project modules.

    Set CV_ANONYMIZER_RUNTIME_DIR for an isolated server or test workspace.
    The default is <repository>/data/private, which is ignored by Git.
    """
    configured_path = os.environ.get("CV_ANONYMIZER_RUNTIME_DIR")
    if configured_path:
        return Path(configured_path).expanduser().resolve()
    return _project_root() / "data" / "private"


def _runtime_paths() -> tuple[Path, Path, Path, Path]:
    runtime_root = _runtime_root()
    return (
        runtime_root / "cv" / "raw",
        runtime_root / "cv" / "anonymized",
        runtime_root / "cv" / "reviews",
        runtime_root / "cv" / "audit" / "anonymize-mapping.csv",
    )


def _write_output(result, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    (output / f"{result.document_id}.json").write_text(result.model_dump_json(indent=2, exclude_none=True), encoding="utf-8")


def _save_review_artifact(source: Path, policy, document_id=None) -> Path | None:
    """Save flagged unusual/uncertain CV and its audit artifact locally."""
    try:
        _, _, review_dir, _ = _runtime_paths()
        review_dir.mkdir(parents=True, exist_ok=True)
        artifact = create_protected_review(source, policy, allowed_root=source.parent)
        return write_review_artifact(artifact, review_dir)
    except Exception:
        return None


def _resolve_mapping_file() -> Path:
    return _runtime_paths()[3]


def _mapping_header(mapping_path: Path) -> list[str] | None:
    import csv

    with mapping_path.open("r", newline="", encoding="utf-8-sig") as handle:
        for row in csv.reader(handle):
            if any(cell.strip() for cell in row):
                return row
    return None


def _ensure_trailing_newline(path: Path) -> None:
    if path.stat().st_size == 0:
        return
    with path.open("rb+") as handle:
        handle.seek(-1, 2)
        if handle.read(1) not in {b"\n", b"\r"}:
            handle.write(b"\n")


def _record_mapping(source_file: Path, anonymized_file: Path, document_id) -> None:
    import csv
    from datetime import datetime

    mapping_path = _resolve_mapping_file()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        mapping_path.parent.mkdir(parents=True, exist_ok=True)
        header = _mapping_header(mapping_path) if mapping_path.is_file() else None
        if header is not None and header != MAPPING_COLUMNS:
            print("mapping_warning=INVALID_HEADER", file=sys.stderr)
            return
        mode = "a" if header is not None else "w"
        if mode == "a":
            _ensure_trailing_newline(mapping_path)
        with mapping_path.open(mode, newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f, lineterminator="\n")
            if header is None:
                writer.writerow(MAPPING_COLUMNS)
            writer.writerow([anonymized_file.name, source_file.name, str(document_id), now_str])
    except (OSError, csv.Error):
        print("mapping_warning=WRITE_FAILED", file=sys.stderr)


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
        out_dir = Path(args.output) if args.output else _runtime_paths()[2]
        artifact = create_protected_review(source, policy, allowed_root=source.parent)
        write_review_artifact(artifact, out_dir)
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


def _resolve_runtime_dirs() -> tuple[Path, Path]:
    input_dir, output_dir, _, _ = _runtime_paths()
    return input_dir, output_dir


def quick_anonymize_command(args: argparse.Namespace) -> int:
    requested = Path(args.filename)
    allowed_exts = {"", ".pdf", ".docx", ".png", ".jpg", ".jpeg"}
    if requested.is_absolute() or requested.parent != Path(".") or requested.suffix.lower() not in allowed_exts:
        print("anonymize_error=SHORTCUT_FILENAME_REQUIRED", file=sys.stderr)
        return 1
    input_dir, output_dir = _resolve_runtime_dirs()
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
    input_dir, output_dir = _resolve_runtime_dirs()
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
    review_parser = sub.add_parser("review", help="Generate a reviewer checklist artifact in data/private/cv/reviews")
    review_parser.add_argument("--input", required=True)
    review_parser.add_argument("--output", help="Directory for review artifacts (default: data/private/cv/reviews)")
    review_parser.add_argument("--policy")
    review_parser.set_defaults(func=review_command)
    validate = sub.add_parser("validate")
    validate.add_argument("--input", required=True)
    validate.set_defaults(func=validate_command)
    quick = sub.add_parser("anonymize", help="Redact one file from data/private/cv/raw by filename")
    quick.add_argument("filename")
    quick.add_argument("--policy")
    quick.add_argument("--manual-review-completed", action="store_true")
    quick.set_defaults(func=quick_anonymize_command)
    batch = sub.add_parser("anonymize-all", help="Redact all supported files in data/private/cv/raw")
    batch.add_argument("--policy")
    batch.add_argument("--manual-review-completed", action="store_true")
    batch.set_defaults(func=anonymize_all_command)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
