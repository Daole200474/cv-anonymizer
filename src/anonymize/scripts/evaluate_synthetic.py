"""Evaluate direct-PII detection against the committed synthetic benchmark.

The evaluator is intentionally text-only. It measures detector behaviour that
can be reproduced in CI without a real CV, OCR engine, or runtime directory.
It never writes source text, detected values, mappings, or artifacts.
"""

# ruff: noqa: E402

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

MODULE_ROOT = Path(__file__).resolve().parents[1]
if str(MODULE_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(MODULE_ROOT / "src"))

from cv_privacy_processor.detectors import (
    ContextDetector,
    HeaderContactDetector,
    RegexDetector,
    VietnameseNameDetector,
    exclude_public_tool_false_positives,
)  # noqa: E402
from cv_privacy_processor.models import Detection  # noqa: E402
from cv_privacy_processor.normalize import language_hints, normalize_text  # noqa: E402
from cv_privacy_processor.redactor import resolve_spans  # noqa: E402


DEFAULT_FIXTURE = Path(__file__).resolve().parents[3] / "data" / "samples" / "synthetic_pii_eval.json"


def _spans_for_record(record: dict[str, Any]) -> list[dict[str, Any]]:
    text = str(record["text"])
    used: set[tuple[int, int]] = set()
    spans: list[dict[str, Any]] = []
    for label in record.get("labels", []):
        entity_type = str(label["entity_type"])
        value = str(label["value"])
        start = text.find(value)
        if start < 0:
            raise ValueError(f"Fixture value is missing from record {record.get('id')}: {entity_type}")
        end = start + len(value)
        if (start, end) in used:
            raise ValueError(f"Fixture label is duplicated in record {record.get('id')}: {entity_type}")
        used.add((start, end))
        spans.append({"entity_type": entity_type, "start": start, "end": end})
    return spans


def detect_direct_pii(text: str) -> list[Detection]:
    """Run the text-based detector subset used before PDF layout hints."""
    normalized = normalize_text(text)
    languages, _uncertain = language_hints(normalized)
    detectors = (RegexDetector(), ContextDetector(), HeaderContactDetector(), VietnameseNameDetector())
    detected = [item for detector in detectors for item in detector.detect(normalized, {"languages": languages})]
    detected = exclude_public_tool_false_positives(normalized, detected)
    return resolve_spans(detected)


def _overlaps(first: dict[str, Any] | Detection, second: dict[str, Any] | Detection) -> bool:
    first_start = first.start if isinstance(first, Detection) else int(first["start"])
    first_end = first.end if isinstance(first, Detection) else int(first["end"])
    second_start = second.start if isinstance(second, Detection) else int(second["start"])
    second_end = second.end if isinstance(second, Detection) else int(second["end"])
    return first_start < second_end and second_start < first_end


def evaluate_fixture(path: Path) -> dict[str, Any]:
    """Return aggregate and per-entity detection metrics for a synthetic fixture."""
    fixture = json.loads(path.read_text(encoding="utf-8"))
    if fixture.get("schema_version") != "1.0" or not isinstance(fixture.get("records"), list):
        raise ValueError("Unsupported synthetic evaluation fixture")

    totals: dict[str, dict[str, int]] = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    record_count = 0
    for record in fixture["records"]:
        if not isinstance(record, dict):
            raise ValueError("Each fixture record must be an object")
        expected = _spans_for_record(record)
        actual = detect_direct_pii(str(record["text"]))
        matched_actual: set[int] = set()
        for target in expected:
            match = next(
                (
                    index
                    for index, found in enumerate(actual)
                    if index not in matched_actual
                    and found.entity_type == target["entity_type"]
                    and _overlaps(target, found)
                ),
                None,
            )
            if match is None:
                totals[target["entity_type"]]["fn"] += 1
            else:
                totals[target["entity_type"]]["tp"] += 1
                matched_actual.add(match)
        for index, found in enumerate(actual):
            if index not in matched_actual:
                totals[found.entity_type]["fp"] += 1
        record_count += 1

    per_entity: dict[str, dict[str, float | int]] = {}
    for entity_type, counts in sorted(totals.items()):
        tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        per_entity[entity_type] = {
            **counts,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0,
        }

    total_tp = sum(item["tp"] for item in totals.values())
    total_fp = sum(item["fp"] for item in totals.values())
    total_fn = sum(item["fn"] for item in totals.values())
    precision = total_tp / (total_tp + total_fp) if total_tp + total_fp else 0.0
    recall = total_tp / (total_tp + total_fn) if total_tp + total_fn else 0.0
    return {
        "fixture": path.name,
        "records": record_count,
        "micro": {
            "tp": total_tp,
            "fp": total_fp,
            "fn": total_fn,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0,
        },
        "per_entity": per_entity,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate direct-PII detection using a synthetic fixture")
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    args = parser.parse_args()
    try:
        result = evaluate_fixture(args.fixture)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"EVALUATION_FAILED: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
