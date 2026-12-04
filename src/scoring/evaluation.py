"""Offline evaluation against independently reviewed requirement labels.

Only explicitly supplied JSON files are read. No LLM, CV discovery or scoring
engine is called; reference scores are derived from the human labels.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

CRITERIA = ("experience", "skills", "tools", "education", "certifications", "languages")
STATUSES = {"matched", "not_matched", "not_evidenced"}


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _identifier(value: object) -> str:
    _require(isinstance(value, str) and bool(value.strip()), "Missing identifier")
    return value


def _number(value: object, upper: float) -> float:
    _require(
        isinstance(value, (float, int)) and not isinstance(value, bool)
        and math.isfinite(value) and 0 <= value <= upper,
        "Invalid numeric value",
    )
    return float(value)


def prepare_labels(jd: dict, document_ids: list[str]) -> dict:
    """Prepare blank human labels without exposing any system predictions."""
    jd_id = _identifier(jd.get("jd_id"))
    requirements = jd.get("requirements")
    _require(isinstance(requirements, list) and bool(requirements), "JD needs requirements")
    ids = [_identifier(item.get("id")) for item in requirements]
    _require(len(set(ids)) == len(ids), "Duplicate requirement identifiers")
    documents = [_identifier(value) for value in document_ids]
    _require(bool(documents) and len(set(documents)) == len(documents), "Invalid document list")
    active = {item.get("criterion") for item in requirements}
    _require(active <= set(CRITERIA), "Unknown criterion")
    _require(all(item.get("priority") in {"required", "preferred"} for item in requirements),
             "Unknown priority")
    weights = {key: _number(jd["weights"][key], 1) for key in active}
    _require(sum(weights.values()) > 0, "Active weights must have a positive sum")
    return {
        "schema_version": 1,
        "pairs": [
            {
                "document_id": document_id, "jd_id": jd_id, "confirmed": False,
                "weights": weights,
                "requirements": [
                    {
                        "id": item["id"], "criterion": item["criterion"],
                        "priority": item["priority"], "jd_requirement": item,
                        "human_status": None, "human_evidence": "",
                    }
                    for item in requirements
                ],
            }
            for document_id in documents
        ],
    }


def _reference_scores(pair: dict) -> tuple[dict, float]:
    axes = {}
    for criterion in CRITERIA:
        items = [r for r in pair["requirements"] if r["criterion"] == criterion]
        if not items:
            continue
        rates = {}
        for priority in ("required", "preferred"):
            group = [r for r in items if r["priority"] == priority]
            if group:
                rates[priority] = sum(r["human_status"] == "matched" for r in group) / len(group)
        if len(rates) == 2:
            score = rates["required"] * 70 + rates["preferred"] * 30
        else:
            score = next(iter(rates.values())) * 100
        axes[criterion] = round(score, 2)
    weights = {key: _number(pair["weights"][key], 1) for key in axes}
    total_weight = sum(weights.values())
    _require(total_weight > 0, "Active weights must have a positive sum")
    effective = {key: round(weight / total_weight, 6) for key, weight in weights.items()}
    return axes, round(sum(axes[key] * effective[key] for key in axes), 2)


def _metrics(counts: dict) -> dict:
    tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
    return {
        **counts,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
    }


def evaluate(labels: dict, predictions: list[dict]) -> dict:
    """Require complete, confirmed labels and exactly the same predicted pairs."""
    _require(labels.get("schema_version") == 1, "Unsupported label schema")
    pairs = labels.get("pairs")
    _require(isinstance(pairs, list) and bool(pairs), "No label pairs")
    indexed = {}
    for item in predictions:
        key = (_identifier(item.get("document_id")), _identifier(item.get("jd_id")))
        _require(key not in indexed, "Duplicate predicted pair")
        indexed[key] = item
    expected_keys = [(_identifier(p.get("document_id")), _identifier(p.get("jd_id"))) for p in pairs]
    _require(len(set(expected_keys)) == len(pairs), "Duplicate label pair")
    _require(set(expected_keys) == set(indexed), "Predicted pairs do not match label pairs")
    overall = dict.fromkeys(("tp", "fp", "fn", "tn"), 0)
    by_criterion = {key: dict(overall) for key in CRITERIA}
    axis_errors: dict[str, list[float]] = {key: [] for key in CRITERIA}
    comparisons = []
    errors = []
    for pair, key in zip(pairs, expected_keys):
        _require(pair.get("confirmed") is True, "Unconfirmed human labels")
        truth = pair.get("requirements")
        _require(isinstance(truth, list) and bool(truth), "Empty human requirements")
        truth_ids = [_identifier(r.get("id")) for r in truth]
        _require(len(set(truth_ids)) == len(truth_ids), "Duplicate human requirement")
        predicted = indexed[key]
        observed = {}
        for req in predicted["requirement_results"]:
            req_id = _identifier(req.get("id"))
            _require(req_id not in observed, "Duplicate predicted requirement")
            observed[req_id] = req
        _require(set(observed) == set(truth_ids), "Requirement coverage differs")
        for req in truth:
            criterion = req.get("criterion")
            _require(criterion in CRITERIA and req.get("priority") in {"required", "preferred"},
                     "Invalid human criterion or priority")
            actual = observed[req["id"]]
            human_status, status = req.get("human_status"), actual.get("status")
            _require(human_status in STATUSES and status in STATUSES, "Missing or invalid status")
            if human_status == "matched":
                _require(isinstance(req.get("human_evidence"), str)
                         and bool(req["human_evidence"].strip()), "Matched label needs evidence")
            _require(actual.get("criterion") == criterion
                     and actual.get("priority") == req["priority"], "Requirement metadata differs")
            human_match, system_match = human_status == "matched", status == "matched"
            bucket = ("tp" if system_match else "fn") if human_match else (
                "fp" if system_match else "tn"
            )
            overall[bucket] += 1
            by_criterion[criterion][bucket] += 1
            if human_status != status:
                errors.append({"document_id": key[0], "jd_id": key[1],
                               "requirement_id": req["id"], "human_status": human_status,
                               "system_status": status, "binary_error": bucket in {"fp", "fn"}})
        axes, human_score = _reference_scores(pair)
        active = set(axes)
        _require(set(predicted["active_criteria"]) == active, "Active criteria differ")
        weight_sum = sum(pair["weights"][c] for c in active)
        for criterion in active:
            expected_weight = round(pair["weights"][criterion] / weight_sum, 6)
            actual_weight = _number(predicted["effective_weights"][criterion], 1)
            _require(abs(actual_weight - expected_weight) < 1e-6, "Scoring weights differ")
            score = _number(predicted["axis_scores"][criterion], 100)
            axis_errors[criterion].append(abs(score - axes[criterion]))
        system_score = _number(predicted["overall_fit_percent"], 100)
        comparisons.append({"document_id": key[0], "jd_id": key[1],
                            "human_axis_scores": axes, "human_score": human_score,
                            "system_score": system_score,
                            "absolute_error": abs(system_score - human_score)})
    return {
        "pair_count": len(pairs), "requirement_count": sum(overall.values()),
        "overall": _metrics(overall),
        "mae": sum(c["absolute_error"] for c in comparisons) / len(comparisons),
        "by_criterion": {
            c: {**_metrics(by_criterion[c]), "pair_count": len(axis_errors[c]),
                "mae": sum(axis_errors[c]) / len(axis_errors[c]) if axis_errors[c] else None}
            for c in CRITERIA
        },
        "comparisons": comparisons, "status_disagreements": errors,
    }


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    prepare = actions.add_parser("prepare", help="Prepare blank labels from a reviewed JD JSON")
    prepare.add_argument("--jd", type=Path, required=True)
    prepare.add_argument("--document-id", action="append", required=True)
    prepare.add_argument("--output", type=Path, required=True)
    summary = actions.add_parser("summarize", help="Compare confirmed labels with results.json")
    summary.add_argument("--labels", type=Path, required=True)
    summary.add_argument("--results", type=Path, action="append", required=True)
    summary.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            report = prepare_labels(_read(args.jd), args.document_id)
        else:
            predictions = []
            for path in args.results:
                payload = _read(path)
                _require(isinstance(payload, list), "Results must be a JSON list")
                predictions.extend(payload)
            report = evaluate(_read(args.labels), predictions)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        # Refuse accidental replacement of labels or a previous experiment.
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
    except (ValueError, KeyError, TypeError, AttributeError, OSError):
        parser.exit(2, "Evaluation failed: check input schema, labels, coverage, weights and output path.\n")
    print("Evaluation file created locally; no source text printed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
