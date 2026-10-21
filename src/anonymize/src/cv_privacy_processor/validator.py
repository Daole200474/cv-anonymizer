from __future__ import annotations

from .detectors.regex_rules import RegexDetector
from .models import ExtractedBlock, Status
from .policy import Policy


def quality_gate(redacted_text: str, blocks: list[ExtractedBlock], policy: Policy, ner_available: bool, manual_review_completed: bool) -> tuple[Status, list[str]]:
    flags: set[str] = set()
    if not redacted_text.strip():
        flags.add("EMPTY_EXTRACTION")
    for block in blocks:
        if block.layout_column == "unknown" or block.layout_confidence < 0.80:
            flags.add("UNCERTAIN_DOCUMENT_LAYOUT")
        if block.extraction_method in {"ocr_required", "unreadable", "unreadable_media"}:
            flags.add("UNREADABLE_OR_UNCOVERED_MEDIA")
        if block.extraction_method == "ocr" and (block.quality is None or block.quality < policy.minimum_ocr_confidence):
            flags.add("LOW_OCR_CONFIDENCE")
        if block.extraction_method == "visual_review_required" and not manual_review_completed:
            flags.add("VISUAL_IDENTIFIER_REVIEW_REQUIRED")
    if RegexDetector().detect(redacted_text):
        flags.add("RESIDUAL_DIRECT_IDENTIFIER")
    if policy.require_ner_for_auto_approval and not ner_available:
        flags.add("LOCAL_NER_UNAVAILABLE")
    if policy.require_manual_review_for_indirect_identifiers and not manual_review_completed:
        flags.add("MANUAL_REVIEW_REQUIRED")
    # Any safety uncertainty prevents automatic approval. "blocked" is reserved for parser/intake errors.
    return (Status.APPROVED if not flags else Status.REVIEW_REQUIRED), sorted(flags)
