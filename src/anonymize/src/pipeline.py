from __future__ import annotations

from pathlib import Path
from .detectors import (
    AwardDetector,
    ContextDetector,
    EducationDetector,
    HeaderContactDetector,
    HeaderLayoutContactDetector,
    HeaderLayoutNameDetector,
    HeaderContactFallbackDetector,
    OrganizationDetector,
    ProjectConfidentialityDetector,
    PublicationDetector,
    ReferenceDetector,
    RegexDetector,
    VietnameseNameDetector,
    EnglishNameDetector,
    exclude_public_tool_false_positives,
    propagate_name_and_contact_aliases,
)
from .extractors import extract_docx, extract_pdf
from .extractors.pdf import ExtractionError
from .intake import IntakeError, inspect_file, convert_docx_to_pdf, check_docx_pdf_drift
from .models import CVData, CVOutput, Detection, ExtractedBlock, Processing, Status
from .normalize import language_hints, normalize_text
from .policy import Policy
from .redaction import (
    INDIRECT,
    SENSITIVE,
    PdfRedactionError,
    PdfRedactionResult,
    flatten_pdf_with_safe_text_layer,
    redact,
    redact_pdf,
    repair_residual_text_layer,
    resolve_spans,
    should_redact,
)
from .audit import (
    ProtectedReviewArtifact,
    QAManifestEntry,
    RedactedReviewBlock,
    ReviewBody,
    append_qa_manifest_entries,
)
from .verification import quality_gate, verify_post_redaction
from datetime import datetime, timezone


def _extract(intake, policy: Policy):
    if intake.source_format == "pdf":
        return extract_pdf(intake.resolved_path, policy.max_pdf_pages, policy.ocr_languages)
    if intake.source_format == "docx":
        return extract_docx(intake.resolved_path, policy.ocr_languages)
    raise IntakeError("UNSUPPORTED_FORMAT")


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
    ranges: list[tuple[ExtractedBlock, int, int]],
    detections: list[Detection],
    high_privacy: bool,
    policy: Policy | None = None,
) -> list[RedactedReviewBlock]:
    """Apply selected spans to each layout fragment without raw-text leakage."""
    selected = [
        item for item in resolve_spans(detections, policy=policy)
        if (item.entity_type in SENSITIVE or (high_privacy and item.entity_type in INDIRECT))
        and should_redact(item, policy)
    ]
    emitted_item_ids: set[int] = set()
    emitted_safe_labels: set[str] = set()
    result: list[RedactedReviewBlock] = []
    for block, start, end in ranges:
        local: list[Detection] = []
        for idx_item, item in enumerate(selected):
            if not (item.start < end and item.end > start):
                continue
            rep = item.replacement
            if item.entity_type in {"PUBLICATION", "AWARD"}:
                if idx_item in emitted_item_ids:
                    rep = ""
                else:
                    emitted_item_ids.add(idx_item)
                    if rep and rep in emitted_safe_labels:
                        rep = ""
                    elif rep:
                        emitted_safe_labels.add(rep)
            local.append(
                Detection(
                    start=max(item.start, start) - start,
                    end=min(item.end, end) - start,
                    entity_type=item.entity_type,
                    confidence=item.confidence,
                    source=item.source,
                    replacement=rep,
                )
            )
        redacted_block, _ = redact(normalize_text(block.text), local, high_privacy=high_privacy, policy=policy)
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
        EnglishNameDetector(),
        ReferenceDetector(),
        EducationDetector(),
        ProjectConfidentialityDetector(),
        OrganizationDetector(),
    ]
    detections = [item for detector in detectors for item in detector.detect(text, {"languages": languages})]
    detections.extend(PublicationDetector().detect_ranges(text, text_ranges))
    detections.extend(AwardDetector().detect_ranges(text, text_ranges))
    detections.extend(HeaderLayoutNameDetector().detect_ranges(text_ranges))
    detections.extend(HeaderLayoutContactDetector().detect_ranges(text_ranges))
    # A label itself must never be converted to [FULL_NAME].
    detections = [
        item for item in detections
        if not (
            item.entity_type == "PERSON_NAME"
            and HeaderContactDetector.is_contact_field_label(text[item.start:item.end])
        )
    ]
    detections = exclude_public_tool_false_positives(text, detections)
    detections.extend(HeaderContactFallbackDetector().detect_fallback(text, detections))
    detections = propagate_name_and_contact_aliases(text, detections)
    redacted, counts = redact(text, detections, high_privacy=policy.high_privacy, policy=policy)
    status, flags = quality_gate(redacted, blocks, policy, manual_review_completed)
    if policy.redact_school and any(item.entity_type in {"SCHOOL", "EDUCATION_PERIOD"} for item in detections):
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
            redacted_blocks=_redacted_review_blocks(ranges, detections, policy.high_privacy, policy=policy),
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
    temp_dir = None
    target_path = path
    docx_risk_flags: list[str] = []

    if path.suffix.lower() == ".docx":
        import tempfile
        temp_dir = tempfile.TemporaryDirectory()
        converted_pdf_path = Path(temp_dir.name) / f"{path.stem}.pdf"
        convert_docx_to_pdf(path, converted_pdf_path)
        drift_result = check_docx_pdf_drift(path, converted_pdf_path)
        if not drift_result["is_valid"]:
            docx_risk_flags.extend(drift_result["risk_flags"])
        target_path = converted_pdf_path

    try:
        intake, blocks, redacted_text, _processing, ranges, detections = _analyze_file(
            target_path, policy, allowed_root, manual_review_completed=False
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
        scan_blocks = [b for b in blocks if b.block_type == "scan_ocr_line"]
        if scan_pages:
            valid_qualities = [b.quality for b in scan_blocks if b.quality is not None]
            avg_quality = sum(valid_qualities) / len(valid_qualities) if valid_qualities else 0.0
            if not valid_qualities or avg_quality < policy.minimum_ocr_confidence:
                if not manual_review_completed:
                    raise PdfRedactionError("PDF_SCAN_MANUAL_REVIEW_REQUIRED")
                raise PdfRedactionError("OCR_CONFIDENCE_TOO_LOW")
        result = redact_pdf(
            intake.resolved_path,
            destination,
            blocks,
            ranges,
            detections,
            redact_embedded_images=redact_embedded_images,
            policy=policy,
        )
        source_text, _source_ranges = _normalized_text_with_ranges(blocks)
        verification = verify_post_redaction(
            destination,
            source_text,
            detections,
            portrait_metadata=result.portrait_metadata,
            policy=policy,
        )
        if verification.residual_pii_detected:
            repair_residual_text_layer(
                destination,
                source_text,
                detections,
                policy=policy,
            )
            verification = verify_post_redaction(
                destination,
                source_text,
                detections,
                portrait_metadata=result.portrait_metadata,
                policy=policy,
            )
            if verification.residual_pii_detected:
                flatten_pdf_with_safe_text_layer(destination, redacted_text)
                verification = verify_post_redaction(
                    destination,
                    source_text,
                    detections,
                    portrait_metadata=result.portrait_metadata,
                    policy=policy,
                )
        if verification.status == Status.BLOCKED:
            destination.unlink(missing_ok=True)
            flag_summary = ",".join(verification.risk_flags) if verification.risk_flags else "FAILED"
            raise PdfRedactionError(f"PDF_REDACTION_VERIFICATION_FAILED:{flag_summary}")

        # Record safe, local-only QA evidence (strictly no PII, no filenames, no raw text)
        qa_entries: list[QAManifestEntry] = []
        for item in result.redaction_entries:
            risk_flags = list(item.get("risk_flags", []))
            if verification.status == Status.REVIEW_REQUIRED:
                risk_flags.extend([f for f in verification.risk_flags if f not in risk_flags])
            if docx_risk_flags:
                risk_flags.extend([f for f in docx_risk_flags if f not in risk_flags])

            verdict = "accepted"
            if "PORTRAIT_SHAPE_UNCERTAIN" in risk_flags:
                verdict = "image_shape_error"
            elif verification.residual_pii_detected:
                verdict = "missed_pii"

            qa_entries.append(
                QAManifestEntry(
                    document_id=str(intake.document_id),
                    page=int(item["page"]),
                    entity_type=str(item["entity_type"]),
                    detector_source=str(item["detector_source"]),
                    confidence=float(item["confidence"]),
                    redaction_geometry=dict(item["redaction_geometry"]),
                    image_masking_strategy=item.get("image_masking_strategy"),
                    risk_flags=risk_flags,
                    reviewer_verdict=verdict,
                )
            )
        append_qa_manifest_entries(qa_entries)

        return result
    finally:
        if temp_dir is not None:
            temp_dir.cleanup()
