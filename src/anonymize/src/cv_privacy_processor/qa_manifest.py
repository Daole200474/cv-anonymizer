from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


FORBIDDEN_KEYS = frozenset({
    "filename", "original_file", "source_file", "raw_text", "text", "value",
    "pii_value", "name", "email", "phone", "address", "mapping", "api_key",
    "secret", "token", "password", "credential",
})


@dataclass(frozen=True)
class QAManifestEntry:
    """A safe, privacy-preserving audit record for a single redaction or document check.

    Per strict privacy requirements:
    MUST contain only:
    - Opaque document ID.
    - Page number.
    - Entity type.
    - Detector source.
    - Confidence.
    - Redaction rectangle/shape metadata.
    - Image masking strategy.
    - Risk flags.
    - Reviewer verdict: accepted / missed_pii / over_redaction / image_shape_error.

    MUST NEVER contain:
    - Original filename.
    - Raw text or PII values.
    - Mapping data.
    - API keys or credentials.
    """

    document_id: str
    page: int
    entity_type: str
    detector_source: str
    confidence: float
    redaction_geometry: dict[str, Any]
    image_masking_strategy: str | None
    risk_flags: list[str]
    reviewer_verdict: str  # "accepted", "missed_pii", "over_redaction", "image_shape_error"

    def to_safe_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["document_id"] = str(data["document_id"])
        for key in list(data.keys()):
            if key.lower() in FORBIDDEN_KEYS:
                data.pop(key)
        return data


def resolve_qa_manifest_path() -> Path:
    configured = os.environ.get("CV_ANONYMIZER_RUNTIME_DIR")
    if configured:
        base = Path(configured).expanduser().resolve()
    else:
        # Default <repo>/data/private
        base = Path(__file__).resolve().parents[4] / "data" / "private"
    return base / "cv" / "audit" / "qa_manifest.jsonl"


def append_qa_manifest_entries(entries: list[QAManifestEntry], path: Path | None = None) -> None:
    if not entries:
        return
    target = path or resolve_qa_manifest_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as f:
        for entry in entries:
            f.write(json.dumps(entry.to_safe_dict(), ensure_ascii=False, default=str) + "\n")
