from __future__ import annotations

from pathlib import Path
from .detectors import (
    AwardDetector,
    ContextDetector,
    EducationDetector,
    EnglishEntityDetector,
    HeaderContactDetector,
    HeaderLayoutContactDetector,
    HeaderLayoutNameDetector,
    OrganizationDetector,
    ProjectConfidentialityDetector,
    PublicationDetector,
    ReferenceDetector,
    RegexDetector,
    VietnameseEntityDetector,
    VietnameseNameDetector,
    exclude_public_tool_false_positives,
)
from .extractors import extract_docx, extract_pdf, extract_png, extract_text
from .extractors.image import ExtractionError
from .intake import IntakeError, inspect_file
from .models import CVData, CVOutput, Detection, ExtractedBlock, Processing, Status
from .normalize import language_hints, normalize_text
from .policy import Policy
from .redactor import INDIRECT, SENSITIVE, redact, resolve_spans
from .review import ProtectedReviewArtifact, RedactedReviewBlock, ReviewBody
from .validator import quality_gate
from datetime import datetime, timezone
from .pdf_redaction import PdfRedactionError, PdfRedactionResult, redact_pdf, verify_pdf_redaction


def _extract(intake, policy: Policy):
    if intake.source_format == "pdf":
        return extract_pdf(intake.resolved_path, policy.max_pdf_pages, policy.ocr_languages)
    if intake.source_format == "docx":
        return extract_docx(intake.resolved_path, policy.ocr_languages)
    if intake.source_format == "txt":
        return extract_text(intake.resolved_path)
    return extract_png(intake.resolved_path, policy.ocr_languages)


def _normalized_text_with_ranges(
    blocks: list[ExtractedBlock],
) -> tuple[str, list[tuple[ExtractedBlock, int, int]]]:
    """Normalize per layout block so global detector offsets remain mappable."""
    fragments: list[str] = []
    ranges: list[tuple[ExtractedBlock, int, int]] = []
    offset = 0
    for block in blocks:
        fragment = normalize_text(block.text)
        if not fragment:
            continue
        if fragments:
            offset += 1  # The newline inserted by join below.
        start = offset
        offset += len(fragment)
        fragments.append(fragment)
        ranges.append((block, start, offset))
    return "\n".join(fragments), ranges


def _redacted_review_blocks(
    ranges: list[tuple[ExtractedBlock, int, int]], detections: list[Detection], high_privacy: bool
) -> list[RedactedReviewBlock]:
    """Apply selected spans to each layout fragment without raw-text leakage."""
    selected = [
        item for item in resolve_spans(detections)
        if item.entity_type in SENSITIVE or (high_privacy and item.entity_type in INDIRECT)
    ]
    result: list[RedactedReviewBlock] = []
    for block, start, end in ranges:
        local = [
            Detection(
                start=max(item.start, start) - start,
                end=min(item.end, end) - start,
                entity_type=item.entity_type,
                confidence=item.confidence,
                source=item.source,
            )
            for item in selected
            if item.start < end and item.end > start
        ]
        redacted_block, _ = redact(normalize_text(block.text), local, high_privacy=high_privacy)
        result.append(
            RedactedReviewBlock(
                page=block.page,
                band=block.layout_band,
                column=block.layout_column,
                reading_order=block.reading_order,
                layout_confidence=block.layout_confidence,
                text=redacted_block,
            )
        )
    return result

def _analyze_file(path: Path, policy: Policy, allowed_root: Path | None = None, manual_review_completed: bool = False):
    """Process one file entirely in memory. Returned JSON never carries original file/path/text on failure."""
    try:
        intake = inspect_file(path, policy, allowed_root)
    except IntakeError:
        # No ID can safely refer to a rejected input until intake succeeds.
        raise
    try:
        blocks = _extract(intake, policy)
    except ExtractionError as exc:
        return (
            intake,
            [],
            "",
            Processing(status=Status.BLOCKED, source_format=intake.source_format, risk_flags=[exc.code]),
            [],
            [],
        )
    text, text_ranges = _normalized_text_with_ranges(blocks)
    languages, uncertain_language = language_hints(text)
    detectors = [
        RegexDetector(),
        ContextDetector(),
        HeaderContactDetector(),
        VietnameseNameDetector(),
        ReferenceDetector(),
        EducationDetector(),
        ProjectConfidentialityDetector(),
        OrganizationDetector(),
        PublicationDetector(),
        AwardDetector(),
    ]
    vi_ner, en_ner = VietnameseEntityDetector(), EnglishEntityDetector()
    # Both adapters are invoked for vi/en/mixed/unknown input; no language guess disables a detector.
    detectors.extend([vi_ner, en_ner])
    detections = [item for detector in detectors for item in detector.detect(text, {"languages": languages})]
    detections.extend(HeaderLayoutNameDetector().detect_ranges(text_ranges))
    detections.extend(HeaderLayoutContactDetector().detect_ranges(text_ranges))
    # A label itself must never be converted to [FULL_NAME], even if a local
    # NER adapter classifies an unusual all-caps layout incorrectly.
    detections = [
        item for item in detections
        if not (
            item.entity_type == "PERSON_NAME"
            and HeaderContactDetector.is_contact_field_label(text[item.start:item.end])
        )
    ]
    detections = exclude_public_tool_false_positives(text, detections)
    redacted, counts = redact(text, detections, high_privacy=policy.high_privacy)
    status, flags = quality_gate(redacted, blocks, policy, vi_ner.available and en_ner.available, manual_review_completed)
    if any(item.entity_type in {"SCHOOL", "EDUCATION_PERIOD"} for item in detections):
        flags = sorted(set(flags) | {"INDIRECT_EDUCATION_IDENTIFIER"})
    methods = sorted({block.extraction_method for block in blocks})
    processing = Processing(status=status, source_format=intake.source_format, extraction_methods=methods, ocr_used="ocr" in methods, manual_review_completed=manual_review_completed, risk_flags=flags, pii_replacement_counts=counts, detected_languages=languages, language_detection_uncertain=uncertain_language)
    # Contract: review/blocked JSON is audit-only and has no redacted CV body.
    return intake, blocks, redacted, processing, text_ranges, detections


def process_file(path: Path, policy: Policy, allowed_root: Path | None = None, manual_review_completed: bool = False) -> CVOutput:
    """Create only the downstream contract; review/blocked outputs omit CV text."""
    intake, _blocks, redacted, processing, _ranges, _detections = _analyze_file(
        path, policy, allowed_root, manual_review_completed
    )
    return CVOutput(document_id=intake.document_id, processing=processing, cv=CVData(redacted_text=redacted) if processing.status == Status.APPROVED else None)


def create_protected_review(path: Path, policy: Policy, allowed_root: Path | None = None) -> ProtectedReviewArtifact:
    """Create a local-only reviewer artifact. It never changes processing status to approved."""
    intake, _blocks, redacted, processing, ranges, detections = _analyze_file(
        path, policy, allowed_root, manual_review_completed=False
    )
    return ProtectedReviewArtifact(
        document_id=intake.document_id,
        created_at=datetime.now(timezone.utc),
        processing=processing,
        review=ReviewBody(
            redacted_text=redacted,
            redacted_blocks=_redacted_review_blocks(ranges, detections, policy.high_privacy),
        ),
    )


def create_anonymized_pdf(
    path: Path,
    destination: Path,
    policy: Policy,
    allowed_root: Path | None = None,
    *,
    redact_embedded_images: bool = True,
    manual_review_completed: bool = False,
) -> PdfRedactionResult:
    """Create an anonymized PDF, including reviewed scan pages with reliable OCR geometry."""
    intake, blocks, _redacted_text, _processing, ranges, detections = _analyze_file(
        path, policy, allowed_root, manual_review_completed=False
    )
    if intake.source_format != "pdf":
        raise PdfRedactionError("PDF_INPUT_REQUIRED")
    if any(block.extraction_method in {"ocr_required", "unreadable"} for block in blocks):
        raise PdfRedactionError("PDF_TEXT_LAYER_REQUIRED")
    pages = {block.page for block in blocks if block.extraction_method not in {"visual_review_required", "blank_page"}}
    scan_pages = {
        page
        for page in pages
        if any(block.page == page and block.block_type == "scan_ocr_line" for block in blocks)
    }
    if scan_pages and not manual_review_completed:
        raise PdfRedactionError("PDF_SCAN_MANUAL_REVIEW_REQUIRED")
    if any(
        block.block_type == "scan_ocr_line"
        and (block.quality is None or block.quality < policy.minimum_ocr_confidence)
        for block in blocks
    ):
        raise PdfRedactionError("OCR_CONFIDENCE_TOO_LOW")
    result = redact_pdf(
        intake.resolved_path,
        destination,
        blocks,
        ranges,
        detections,
        redact_embedded_images=redact_embedded_images,
    )
    source_text, _source_ranges = _normalized_text_with_ranges(blocks)
    if not verify_pdf_redaction(destination, source_text, detections):
        destination.unlink(missing_ok=True)
        raise PdfRedactionError("PDF_REDACTION_VERIFICATION_FAILED")
    return result
