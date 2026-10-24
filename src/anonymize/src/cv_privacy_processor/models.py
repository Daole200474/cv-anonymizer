from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Status(str, Enum):
    APPROVED = "approved"
    REVIEW_REQUIRED = "review_required"
    BLOCKED = "blocked"


class Detection(BaseModel):
    model_config = ConfigDict(frozen=True)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    entity_type: str
    confidence: float = Field(ge=0, le=1)
    source: str


class ExtractedBlock(BaseModel):
    page: int = Field(ge=1)
    block_type: str
    text: str
    extraction_method: str
    quality: float | None = Field(default=None, ge=0, le=1)
    source_region: tuple[float, float, float, float] | None = None
    page_height: float | None = Field(default=None, gt=0)
    font_size: float | None = Field(default=None, gt=0)
    # Geometry-only hints used by the protected reviewer view. They never
    # store the source file or unredacted content.
    layout_band: int = Field(default=1, ge=1)
    layout_column: str = "single"
    reading_order: int = Field(default=0, ge=0)
    layout_confidence: float = Field(default=1.0, ge=0, le=1)


class IntakeResult(BaseModel):
    document_id: UUID
    resolved_path: Path
    source_format: Literal["pdf", "docx", "png", "txt", "jpg", "jpeg"]


class Processing(BaseModel):
    status: Status
    source_format: Literal["pdf", "docx", "png", "txt", "jpg", "jpeg"]
    extraction_methods: list[str] = []
    ocr_used: bool = False
    manual_review_completed: bool = False
    risk_flags: list[str] = []
    pii_replacement_counts: dict[str, int] = {}
    detected_languages: list[Literal["vi", "en"]] = []
    language_detection_uncertain: bool = True


class Experience(BaseModel):
    role: str | None = None
    duration_years: float | None = None
    organization: str | None = None
    description: str | None = None


class CVData(BaseModel):
    redacted_text: str
    skills: list[str] = []
    education: list[str] = []
    experience: list[Experience] = []


class CVOutput(BaseModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    document_id: UUID
    processing: Processing
    cv: CVData | None = None
