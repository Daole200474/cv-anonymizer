from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .models import Processing, Status


class RedactedReviewBlock(BaseModel):
    """A redacted layout fragment for local review; never the source text."""
    page: int = Field(ge=1)
    band: int = Field(ge=1)
    column: str
    reading_order: int = Field(ge=0)
    layout_confidence: float = Field(ge=0, le=1)
    text: str


class ReviewBody(BaseModel):
    """Local-only content. This model is deliberately not the downstream JSON contract."""
    redacted_text: str
    # This preserves PDF page/column reading order without retaining raw text.
    redacted_blocks: list[RedactedReviewBlock] = Field(default_factory=list)
    checklist: list[str] = Field(default_factory=lambda: [
        "CHECK_DIRECT_IDENTIFIERS",
        "CHECK_PROFILE_PHOTO_AND_QR",
        "CHECK_UNREADABLE_MEDIA",
        "CHECK_INDIRECT_IDENTIFIERS",
        "CHECK_OCR_QUALITY",
        "CHECK_CROSS_PAGE_SECTION_CONTINUITY",
    ])


class ProtectedReviewArtifact(BaseModel):
    """Never write this artifact to the normal downstream output directory."""
    model_config = ConfigDict(extra="forbid")
    artifact_type: str = "protected_review_v2"
    document_id: UUID
    created_at: datetime
    processing: Processing
    review: ReviewBody


def write_review_artifact(artifact: ProtectedReviewArtifact, output: Path) -> Path:
    """Write only a UUID-named local artifact; callers must ensure directory access control."""
    output.mkdir(parents=True, exist_ok=True)
    target = output / f"{artifact.document_id}.review.json"
    target.write_text(artifact.model_dump_json(indent=2, exclude_none=True), encoding="utf-8")
    return target
