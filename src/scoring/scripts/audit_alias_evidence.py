"""Audit source-linked development pairs without changing the runtime vocabulary."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.scoring import rubric  # noqa: E402

FIXTURE = REPO_ROOT / "src/scoring/tests/fixtures/alias_evidence_cases.json"
RUBRIC = REPO_ROOT / "data/rubrics/matching-aliases.json"


def confusion(rows: list[dict], prediction: str) -> dict:
    counts = {key: 0 for key in ("tp", "fp", "fn", "tn")}
    for row in rows:
        truth, actual = row["expected_alias"], row[prediction]
        counts[("tp" if actual else "fn") if truth else ("fp" if actual else "tn")] += 1
    tp, fp, fn = (counts[key] for key in ("tp", "fp", "fn"))
    return {
        **counts,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
    }


def audit(data: dict) -> dict:
    """Keep lexical equivalence separate from directional requirement satisfaction."""
    seen = set()
    rows = []
    for case in data["cases"]:
        if case["id"] in seen:
            raise ValueError(f"Duplicate case id: {case['id']}")
        seen.add(case["id"])
        if not case.get("source_ids") or any(s not in data["sources"] for s in case["source_ids"]):
            raise ValueError(f"Missing source for case: {case['id']}")
        if type(case["expected_alias"]) is not bool or (
            "expected_match" in case and type(case["expected_match"]) is not bool
        ):
            raise ValueError(f"Expected a boolean label: {case['id']}")
        canonical_jd = rubric._canonical_phrase(case["jd"])
        canonical_cv = rubric._canonical_phrase(case["cv"])
        matched, tier, _ = rubric.match_detail(case["jd"], case["cv"], allow_semantic=False)
        row = {
            **case,
            "literal_alias": rubric._norm(case["jd"]) == rubric._norm(case["cv"]),
            "current_alias": canonical_jd == canonical_cv,
            "canonical_jd": canonical_jd,
            "canonical_cv": canonical_cv,
            "actual_match": matched,
            "match_tier": tier,
        }
        row["alias_passed"] = row["current_alias"] == row["expected_alias"]
        if "expected_match" in case:
            row["direction_passed"] = matched == case["expected_match"]
        rows.append(row)
    directional = [r for r in rows if "expected_match" in r]
    by_basis = {}
    for basis in sorted({r["label_basis"] for r in rows}):
        part = [r for r in rows if r["label_basis"] == basis]
        by_basis[basis] = {"count": len(part), "alias_passed": sum(r["alias_passed"] for r in part)}
    return {
        "scope": "Source-linked development audit; not independent CV/JD accuracy or calibration.",
        "semantic_enabled": False,
        "case_count": len(rows),
        "alias_passed": sum(r["alias_passed"] for r in rows),
        "literal_baseline": confusion(rows, "literal_alias"),
        "current_aliases": confusion(rows, "current_alias"),
        "direction_count": len(directional),
        "direction_passed": sum(r["direction_passed"] for r in directional),
        "by_label_basis": by_basis,
        "unresolved_ids": [r["id"] for r in rows if not r["alias_passed"] or r.get("direction_passed") is False],
        "cases": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Optional JSON report path; runtime outputs belong under data/private/results/evaluation/.")
    args = parser.parse_args()
    result = audit(json.loads(FIXTURE.read_text(encoding="utf-8")))
    result["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
    result["sha256"] = {
        str(path.relative_to(REPO_ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (FIXTURE, RUBRIC, Path(rubric.__file__), Path(__file__))
    }
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "cases"}, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
