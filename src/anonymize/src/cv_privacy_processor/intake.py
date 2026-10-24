from __future__ import annotations

from pathlib import Path
from uuid import uuid4
import zipfile

from .models import IntakeResult
from .policy import Policy

MAGIC = {
    ".pdf": b"%PDF-",
    ".png": b"\x89PNG\r\n\x1a\n",
    ".docx": b"PK\x03\x04",
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
}


class IntakeError(ValueError):
    """Safe error: callers must log only its code, never the input path."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _within_root(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def inspect_file(path: Path, policy: Policy, allowed_root: Path | None = None) -> IntakeResult:
    try:
        resolved = path.resolve(strict=True)
    except (OSError, RuntimeError):
        raise IntakeError("INPUT_NOT_FOUND") from None
    if not resolved.is_file() or resolved.is_symlink():
        raise IntakeError("INPUT_NOT_REGULAR_FILE")
    if allowed_root is not None and not _within_root(resolved, allowed_root.resolve()):
        raise IntakeError("INPUT_OUTSIDE_ALLOWED_ROOT")
    suffix = resolved.suffix.lower()
    if suffix not in policy.allowed_extensions:
        raise IntakeError("UNSUPPORTED_FORMAT")
    if resolved.stat().st_size > policy.max_file_mb * 1024 * 1024:
        raise IntakeError("FILE_TOO_LARGE")
    try:
        with resolved.open("rb") as handle:
            signature = handle.read(1024)
    except OSError:
        raise IntakeError("INPUT_UNREADABLE") from None
    # ISO 32000 permits a PDF header early in the file; some generators prefix a newline.
    # Only leading ASCII whitespace is accepted, never arbitrary bytes before the header.
    if suffix == ".txt":
        try:
            signature.decode("utf-8")
            valid_signature = b"\0" not in signature
        except UnicodeDecodeError:
            valid_signature = False
    elif suffix in {".png", ".jpg", ".jpeg"}:
        valid_signature = signature.startswith(MAGIC[".png"]) or signature.startswith(MAGIC[".jpg"])
    else:
        valid_signature = (
            signature.lstrip(b" \t\r\n\f\v").startswith(MAGIC[".pdf"])
            if suffix == ".pdf"
            else signature.startswith(MAGIC[suffix])
        )
    if not valid_signature:
        raise IntakeError("SIGNATURE_MISMATCH")
    if suffix == ".docx":
        _check_docx_archive(resolved)
    return IntakeResult(document_id=uuid4(), resolved_path=resolved, source_format=suffix[1:])


def _check_docx_archive(path: Path) -> None:
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            expanded = sum(item.file_size for item in infos)
            compressed = sum(item.compress_size for item in infos)
            if len(infos) > 2000 or expanded > 100 * 1024 * 1024:
                raise IntakeError("DOCX_ARCHIVE_LIMIT")
            if compressed and expanded / compressed > 100:
                raise IntakeError("DOCX_SUSPICIOUS_COMPRESSION")
            if "word/document.xml" not in archive.namelist():
                raise IntakeError("DOCX_INVALID_STRUCTURE")
    except zipfile.BadZipFile:
        raise IntakeError("DOCX_INVALID_ARCHIVE") from None
