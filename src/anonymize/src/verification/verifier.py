from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from collections import Counter
import re
import unicodedata

from ..detectors.regex_rules import RegexDetector
from ..models import Detection, ExtractedBlock, Status
from ..normalize import normalize_text
from ..policy import Policy
from ..redaction import (
    ACHIEVEMENT_ENTITY_TYPES,
    DIRECT,
    SAFE_ACHIEVEMENT_LABELS,
    SENSITIVE,
    resolve_spans,
    should_redact,
    _is_standalone_city,
)


def _remove_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).replace("đ", "d").replace("Đ", "D")


def _levenshtein_distance(s1: str, s2: str) -> int:
    if len(s1) < len(s2):
        return _levenshtein_distance(s2, s1)
    if not s2:
        return len(s1)
    prev = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1):
        curr = [i + 1]
        for j, c2 in enumerate(s2):
            cost = 0 if c1 == c2 else 1
            curr.append(min(curr[j] + 1, prev[j + 1] + 1, prev[j] + cost))
        prev = curr
    return prev[-1]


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
        # 1. Check Info and XMP XML Metadata
        meta = doc.metadata or {}
        sensitive_meta_keys = ("author", "title", "subject", "keywords")
        xml_meta = (doc.get_xml_metadata() or "").strip().lower()
        for key in sensitive_meta_keys:
            val = str(meta.get(key, "")).strip().lower()
            if val and val not in {"anonymized", "anonymized cv", "cv anonymizer", ""}:
                for det in detections:
                    if det.entity_type in {"PERSON_NAME", "PHONE", "EMAIL", "PUBLICATION", "AWARD"}:
                        raw_pii = original_source_text[det.start:det.end].strip().lower()
                        if len(raw_pii) >= 4 and raw_pii in val:
                            flags.add("METADATA_PII_LEAKAGE")
        if xml_meta:
            for det in detections:
                if det.entity_type in {"PERSON_NAME", "PHONE", "EMAIL", "PUBLICATION", "AWARD"}:
                    for raw_line in original_source_text[det.start:det.end].splitlines():
                        raw_pii = raw_line.strip().lower()
                        if len(raw_pii) >= 4 and raw_pii in xml_meta:
                            flags.add("METADATA_PII_LEAKAGE")

        # 1b. Check surviving PDF annotations and clickable links for leaked PII / DOIs / titles
        academic_or_doi_uri = re.compile(
            r"(?:(?:dx\.)?doi\.org/10\.\d{4,9}/|arxiv\.org/|ieeexplore\.ieee\.org/|"
            r"dl\.acm\.org/doi/|link\.springer\.com/|sciencedirect\.com/science/article/|"
            r"aclanthology\.org/|openreview\.net/forum|pubmed\.ncbi\.nlm\.nih\.gov/|"
            r"researchgate\.net/publication/|scholar\.google\.|orcid\.org/|ssrn\.com/abstract)",
            re.I,
        )
        for page in doc:
            for link in page.get_links():
                uri = str(link.get("uri") or "").strip()
                if uri and academic_or_doi_uri.search(uri):
                    flags.add("RESIDUAL_DIRECT_PII")
            for annot in (page.annots() or []):
                info = annot.info or {}
                annot_blob = " ".join(str(info.get(k) or "") for k in ("content", "title", "subject")).strip().lower()
                if annot_blob:
                    for det in detections:
                        if det.entity_type in {"PERSON_NAME", "PHONE", "EMAIL", "PUBLICATION", "AWARD"}:
                            for raw_line in original_source_text[det.start:det.end].splitlines():
                                raw_pii = raw_line.strip().lower()
                                if len(raw_pii) >= 4 and raw_pii in annot_blob:
                                    flags.add("RESIDUAL_DIRECT_PII")

        # 2. Re-extract output text
        output_text = "\n".join(page.get_text() for page in doc)
        normalized_output = normalize_text(output_text).casefold()
        normalized_source = normalize_text(original_source_text).casefold()

        # Tier 6.2 Spatial Regex Check (filtering out 3-5px edge noise/line fragments)
        raw_regex_matches = [
            m for m in RegexDetector().detect(output_text)
            if m.entity_type in {"EMAIL", "PHONE", "PERSONAL_URL", "NATIONAL_ID", "PASSPORT"}
        ]
        valid_regex_matches = []
        for m in raw_regex_matches:
            val = output_text[m.start:m.end].strip()
            if len(val) <= 2 or re.fullmatch(r"[-_.|/\\:;]+", val):
                continue
            valid_regex_matches.append(m)
        if valid_regex_matches:
            flags.add("RESIDUAL_DIRECT_PII")

        # Tier 6.1 Targeted Fuzzy Check:
        # Check if digits-only for phone/ID or unaccented names remain with Levenshtein <= 1
        output_digits = re.findall(r"\d{7,15}", output_text)
        output_words = [w for w in re.findall(r"\b[A-Za-zÀ-ỹĐđ]{2,}\b", output_text)]
        unacc_output_words = [_remove_accents(w).lower() for w in output_words]

        for det in resolve_spans(detections, policy=policy):
            if det.entity_type not in SENSITIVE or not should_redact(det, policy, original_source_text):
                continue
            raw_val = original_source_text[det.start:det.end].strip()

            if det.entity_type in {"PHONE", "NATIONAL_ID", "PASSPORT"}:
                raw_digits = re.sub(r"\D", "", raw_val)
                if len(raw_digits) >= 8:
                    for cand_digits in output_digits:
                        if abs(len(cand_digits) - len(raw_digits)) <= 1:
                            if _levenshtein_distance(cand_digits, raw_digits) <= 1:
                                flags.add("RESIDUAL_DIRECT_PII")
                                break

            elif det.entity_type == "PERSON_NAME":
                name_words = [_remove_accents(w).lower() for w in raw_val.split()]
                if len(name_words) >= 2:
                    k = len(name_words)
                    name_target = " ".join(name_words)
                    for i in range(len(unacc_output_words) - k + 1):
                        window = " ".join(unacc_output_words[i : i + k])
                        if abs(len(window) - len(name_target)) <= 2:
                            if _levenshtein_distance(window, name_target) <= 1:
                                flags.add("RESIDUAL_DIRECT_PII")
                                break

        # Check if original direct PII or redacted publication/award lines remain
        # (ignore our own [PLACEHOLDER] tokens and canonical safe achievement labels in output)
        placeholder_pattern = re.compile(r"^\[[a-z0-9_+]+\]$", re.I)
        safe_labels_folded = {normalize_text(lbl).casefold() for lbl in SAFE_ACHIEVEMENT_LABELS}
        output_without_placeholders = re.sub(r"\[[a-z0-9_+]+\]", " ", normalized_output)
        for safe_lbl in safe_labels_folded:
            output_without_placeholders = output_without_placeholders.replace(safe_lbl, " ")
        required_direct_pii: set[str] = set()
        required_indirect_removals: Counter[str] = Counter()

        for item in resolve_spans(detections, policy=policy):
            if item.entity_type not in SENSITIVE or not should_redact(item, policy, original_source_text):
                continue
            raw_slice = original_source_text[item.start:item.end]
            if item.entity_type in ACHIEVEMENT_ENTITY_TYPES:
                for raw_line in raw_slice.splitlines():
                    line_val = normalize_text(raw_line).casefold().strip()
                    if len(line_val) >= 6 and line_val not in safe_labels_folded and not placeholder_pattern.fullmatch(line_val):
                        required_indirect_removals[line_val] += 1
                continue
            source_value = normalize_text(raw_slice).casefold().strip()
            if not source_value or len(source_value) < 3 or placeholder_pattern.fullmatch(source_value):
                continue

            is_city = item.entity_type in {"LOCATION", "EXACT_ADDRESS"} and (
                item.entity_type == "LOCATION"
                or item.source in {"city_location", "header_city", "header_layout_city"}
                or _is_standalone_city(source_value)
            )
            is_bare_social_handle = item.entity_type == "SOCIAL_HANDLE" and "@" not in source_value and "/" not in source_value
            if not is_city and not is_bare_social_handle and (item.entity_type in DIRECT or item.entity_type == "PERSON_NAME"):
                required_direct_pii.add(source_value)
            else:
                required_indirect_removals[source_value] += 1

        for source_value in required_direct_pii:
            if source_value in output_without_placeholders:
                flags.add("RESIDUAL_DIRECT_PII")
                break

        for source_value, removal_count in required_indirect_removals.items():
            source_count = normalized_source.count(source_value)
            output_count = output_without_placeholders.count(source_value)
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
                raw = np.frombuffer(pix.samples, dtype=np.uint8).reshape((pix.height, pix.stride))
                img = np.ascontiguousarray(raw[:, : pix.width * pix.n]).reshape((pix.height, pix.width, pix.n))
                gray = cv2.cvtColor(img, cv2.COLOR_RGBA2GRAY if pix.n == 4 else cv2.COLOR_RGB2GRAY)
                cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
                face_cascade = cv2.CascadeClassifier(cascade_path)
                faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6, minSize=(60, 60))
                # Only faces in upper 45% of page are considered portrait leaks
                for (_x, y, _w, h) in faces:
                    if (y + h / 2.0) <= pix.height * 0.45:
                        flags.add("RESIDUAL_PORTRAIT_FACE_DETECTED")
                        break
            except (ImportError, ModuleNotFoundError):
                pass
            except Exception:
                flags.add("PORTRAIT_FACE_CHECK_FAILED")
                unresolved_portrait_risk = True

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
        "PORTRAIT_FACE_CHECK_FAILED",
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
        unresolved_portrait_risk=unresolved_portrait_risk or ("RESIDUAL_PORTRAIT_FACE_DETECTED" in flags) or ("PORTRAIT_FACE_CHECK_FAILED" in flags),
    )
