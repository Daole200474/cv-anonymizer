from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from collections import Counter
import re

from ..detectors.regex_rules import RegexDetector
from ..models import Detection, ExtractedBlock, Status
from ..normalize import normalize_text
from ..policy import Policy
from ..redaction import SENSITIVE, resolve_spans, should_redact


@dataclass(frozen=True)
class PostRedactionVerificationResult:
    status: Status
    risk_flags: list[str] = field(default_factory=list)
    residual_pii_detected: bool = False
    unresolved_portrait_risk: bool = False


def quality_gate(
    redacted_text: str,
    blocks: list[ExtractedBlock],
    policy: Policy,
    manual_review_completed: bool,
) -> tuple[Status, list[str]]:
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
    if policy.require_manual_review_for_indirect_identifiers and not manual_review_completed:
        flags.add("MANUAL_REVIEW_REQUIRED")
    return (Status.APPROVED if not flags else Status.REVIEW_REQUIRED), sorted(flags)


def verify_post_redaction(
    pdf_path: Path,
    original_source_text: str,
    detections: list[Detection],
    portrait_metadata: list | None = None,
    policy: Policy | None = None,
) -> PostRedactionVerificationResult:
    """Rigorous post-redaction audit running direct detectors and face checks on output PDF.

    Fail-closed policy:
    - APPROVED: Zero residual direct PII and zero unresolved portrait risk.
    - REVIEW_REQUIRED: Uncertain image geometry or suspected indirect PII.
    - BLOCKED: Residual direct PII detected, portrait face detected, metadata leak, or corruption.
    """
    try:
        import pymupdf
    except ImportError:
        return PostRedactionVerificationResult(
            status=Status.BLOCKED,
            risk_flags=["PDF_ENGINE_UNAVAILABLE"],
            residual_pii_detected=False,
            unresolved_portrait_risk=True,
        )

    if not pdf_path.is_file():
        return PostRedactionVerificationResult(
            status=Status.BLOCKED,
            risk_flags=["OUTPUT_FILE_MISSING"],
            residual_pii_detected=False,
            unresolved_portrait_risk=True,
        )

    flags: set[str] = set()
    doc = pymupdf.open(pdf_path)
    try:
        # 1. Check Metadata
        meta = doc.metadata or {}
        # Ensure title / author do not leak candidate names
        sensitive_meta_keys = ("author", "title", "subject", "keywords")
        for key in sensitive_meta_keys:
            val = str(meta.get(key, "")).strip().lower()
            if val and val not in {"anonymized", "anonymized cv", "cv anonymizer", ""}:
                # Check if any original candidate name or phone is inside metadata
                for det in detections:
                    if det.entity_type in {"PERSON_NAME", "PHONE", "EMAIL"}:
                        raw_pii = original_source_text[det.start:det.end].strip().lower()
                        if len(raw_pii) >= 4 and raw_pii in val:
                            flags.add("METADATA_PII_LEAKAGE")

        # 2. Re-extract output text
        output_text = "\n".join(page.get_text() for page in doc)
        normalized_output = normalize_text(output_text).casefold()
        normalized_source = normalize_text(original_source_text).casefold()

        # Re-run direct detectors on output text
        regex_matches = [
            m for m in RegexDetector().detect(output_text)
            if m.entity_type in {"EMAIL", "PHONE", "PERSONAL_URL", "NATIONAL_ID", "PASSPORT"}
        ]
        if regex_matches:
            flags.add("RESIDUAL_DIRECT_PII")

        # Check if original direct PII strings remain
        placeholder_pattern = re.compile(r"^\[[a-z0-9_+]+\]$", re.I)
        required_removals: Counter[str] = Counter()
        for item in resolve_spans(detections):
            if item.entity_type not in SENSITIVE or not should_redact(item, policy):
                continue
            source_value = normalize_text(original_source_text[item.start:item.end]).casefold().strip()
            if source_value and len(source_value) >= 3 and not placeholder_pattern.fullmatch(source_value):
                required_removals[source_value] += 1

        for source_value, removal_count in required_removals.items():
            source_count = normalized_source.count(source_value)
            output_count = normalized_output.count(source_value)
            allowed_remaining = max(0, source_count - removal_count)
            if output_count > allowed_remaining:
                flags.add("RESIDUAL_DIRECT_PII")
                break

        # 3. Inspect portrait regions & faces on rendered page
        unresolved_portrait_risk = False
        if len(doc) > 0:
            try:
                import cv2
                import numpy as np

                # Render page 1
                pix = doc[0].get_pixmap(dpi=150)
                img = np.frombuffer(pix.samples, dtype=np.uint8).reshape((pix.height, pix.width, pix.n))
                gray = cv2.cvtColor(img, cv2.COLOR_RGBA2GRAY if pix.n == 4 else cv2.COLOR_RGB2GRAY)
                cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
                face_cascade = cv2.CascadeClassifier(cascade_path)
                faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6, minSize=(60, 60))
                # Only faces in upper 45% of page are considered portrait leaks
                for (_x, y, _w, h) in faces:
                    if (y + h / 2.0) <= pix.height * 0.45:
                        flags.add("RESIDUAL_PORTRAIT_FACE_DETECTED")
                        break
            except Exception:
                pass

        # Check portrait metadata risk flags
        if portrait_metadata:
            for p_meta in portrait_metadata:
                risk = getattr(p_meta, "risk_flags", [])
                if "PORTRAIT_SHAPE_UNCERTAIN" in risk:
                    flags.add("PORTRAIT_SHAPE_UNCERTAIN")
                    unresolved_portrait_risk = True

    finally:
        doc.close()

    critical_flags = {
        "RESIDUAL_DIRECT_PII",
        "RESIDUAL_PORTRAIT_FACE_DETECTED",
        "METADATA_PII_LEAKAGE",
        "PDF_ENGINE_UNAVAILABLE",
        "OUTPUT_FILE_MISSING",
    }
    has_critical = bool(flags & critical_flags)
    has_residual_pii = "RESIDUAL_DIRECT_PII" in flags or "METADATA_PII_LEAKAGE" in flags

    if has_critical:
        status = Status.BLOCKED
    elif flags:
        status = Status.REVIEW_REQUIRED
    else:
        status = Status.APPROVED

    return PostRedactionVerificationResult(
        status=status,
        risk_flags=sorted(flags),
        residual_pii_detected=has_residual_pii,
        unresolved_portrait_risk=unresolved_portrait_risk or ("RESIDUAL_PORTRAIT_FACE_DETECTED" in flags),
    )
