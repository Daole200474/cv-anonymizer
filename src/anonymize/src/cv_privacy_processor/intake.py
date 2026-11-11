from __future__ import annotations

from .intake.inspector import (
    MAGIC,
    SUPPORTED_INPUT_EXTENSIONS,
    IntakeError,
    inspect_file,
    _within_root,
    _check_docx_archive,
)

__all__ = [
    "MAGIC",
    "SUPPORTED_INPUT_EXTENSIONS",
    "IntakeError",
    "inspect_file",
    "_within_root",
    "_check_docx_archive",
]
