"""Audit cached threshold decisions; no inference, credentials or network calls."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
GRID = np.arange(1001, dtype=float) / 1000


def count_grid(rows: list[dict], thresholds, weights=None) -> dict:
    thresholds = np.asarray(thresholds, dtype=float)
    labels = np.array([r["expected"] for r in rows], dtype=bool)
    scores = np.array([r["semantic_score"] if r["semantic_score"] is not None else -np.inf for r in rows])
    rules = np.array([r["rule_match"] for r in rows], dtype=bool)
    weights = np.ones((1, len(rows))) if weights is None else np.asarray(weights, dtype=float)
    if weights.ndim != 2 or weights.shape[1] != len(rows) or not np.isfinite(weights).all() or (weights < 0).any():
        raise ValueError("Invalid bootstrap weights")
    predicted = rules[None, :] | (scores[None, :] >= thresholds[:, None])
    tp = predicted[:, labels].astype(float) @ weights[:, labels].T
    fp = predicted[:, ~labels].astype(float) @ weights[:, ~labels].T
    positive = weights[:, labels].sum(axis=1)[None, :]
    negative = weights[:, ~labels].sum(axis=1)[None, :]
    return {"tp": tp, "fp": fp, "fn": positive - tp, "tn": negative - fp}


def ratio(numerator, denominator):
    return np.divide(numerator, denominator, out=np.full_like(numerator, np.nan, dtype=float), where=denominator != 0)


def best_indices(counts: dict, thresholds, beta=1.0):
    if not np.isfinite(beta) or beta <= 0:
        raise ValueError("Beta must be positive")
    tp, fp, fn = (counts[k] for k in ("tp", "fp", "fn"))
    f = ratio((1 + beta**2) * tp, (1 + beta**2) * tp + beta**2 * fn + fp)
    precision = np.nan_to_num(ratio(tp, tp + fp), nan=-1.0)
    best_f = np.nanmax(f, axis=0)
    tied_f = np.isclose(f, best_f[None, :], rtol=0, atol=1e-12)
    best_p = np.max(np.where(tied_f, precision, -1), axis=0)
    tied = tied_f & np.isclose(precision, best_p[None, :], rtol=0, atol=1e-12)
    return np.max(np.where(tied, np.arange(len(thresholds))[:, None], -1), axis=0)


def one_result(counts, index, threshold, replicate=0, beta=1.0):
    c = {k: int(counts[k][index, replicate]) for k in ("tp", "fp", "fn", "tn")}
    tp, fp, fn = (c[k] for k in ("tp", "fp", "fn"))
    return {"threshold": float(threshold), **c,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "f_beta": (1 + beta**2) * tp / ((1 + beta**2) * tp + beta**2 * fn + fp)
            if (1 + beta**2) * tp + beta**2 * fn + fp else None}


def optimize(rows, thresholds=GRID, beta=1.0):
    if {r["expected"] for r in rows} != {True, False}:
        return None
    counts = count_grid(rows, thresholds)
    index = int(best_indices(counts, thresholds, beta)[0])
    return one_result(counts, index, thresholds[index], beta=beta)


def exact_audit(rows):
    scores = sorted({float(r["semantic_score"]) for r in rows if r["semantic_score"] is not None and 0 <= r["semantic_score"] <= 1})
    thresholds = sorted({0.0, 1.0, *scores})
    best = optimize(rows, thresholds)
    if best is None:
        return None
    rejected = [s for s in scores if s < best["threshold"]]
    accepted = [s for s in scores if s >= best["threshold"]]
    counts = count_grid(rows, thresholds)
    precision = ratio(counts["tp"], counts["tp"] + counts["fp"])
    precision_with_tp = precision[counts["tp"] > 0]
    values = np.array([r["semantic_score"] if r["semantic_score"] is not None else -np.inf for r in rows])
    rules = np.array([r["rule_match"] for r in rows], dtype=bool)
    decision_patterns = rules[None, :] | (values[None, :] >= np.asarray(thresholds)[:, None])
    return {"exact_optimum": best,
            "equivalent_interval": {"lower": max(rejected) if rejected else 0,
                                    "lower_inclusive": not rejected, "upper_inclusive": min(accepted) if accepted else 1},
            "evaluated_threshold_points": len(thresholds),
            "attainable_decision_patterns": len(np.unique(decision_patterns, axis=0)),
            "maximum_sample_accuracy": float(np.max((counts["tp"] + counts["tn"]) / len(rows))),
            "maximum_precision_with_tp": float(np.max(precision_with_tp)) if precision_with_tp.size else None,
            "precision_90_with_tp_feasible": bool(np.any((precision >= 0.9) & (counts["tp"] > 0)))}


def grouped_folds(rows, axes):
    keys = sorted({tuple(r[a] for a in axes) for r in rows})
    folds, combined = [], Counter()
    covered = 0
    for key in keys:
        validation = [r for r in rows if tuple(r[a] for a in axes) == key]
        # For two-way folds exclude either shared CV OR shared JD from training.
        training = [r for r in rows if all(r[a] != value for a, value in zip(axes, key))]
        best = optimize(training)
        if best is None:
            folds.append({"train_count": len(training), "test_count": len(validation), "selected": None})
            continue
        c = count_grid(validation, [best["threshold"]])
        result = one_result(c, 0, best["threshold"])
        combined.update({k: result[k] for k in ("tp", "fp", "fn", "tn")})
        covered += len(validation)
        folds.append({"train_count": len(training), "test_count": len(validation), "selected": best["threshold"],
                      "validation": result})
    return {"axes": axes, "folds": folds, "coverage": covered, "total": len(rows),
            "threshold_counts": dict(Counter(str(f["selected"]) for f in folds if f["selected"] is not None)),
            "out_of_fold_counts": dict(combined)}


def percentile_summary(values):
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    return {"valid_replicates": len(values), "minimum": float(values.min()) if values.size else None,
            "q025": float(np.quantile(values, .025)) if values.size else None,
            "median": float(np.median(values)) if values.size else None,
            "q975": float(np.quantile(values, .975)) if values.size else None,
            "maximum": float(values.max()) if values.size else None}


def crossed_bootstrap(rows, repeats=1000, seed=42):
    if not rows or repeats <= 0:
        raise ValueError("Bootstrap needs rows and positive repetitions")
    rng = np.random.default_rng(seed)
    weights = np.ones((repeats, len(rows)))
    for axis in ("cv_id", "jd_id"):
        unique = sorted({r[axis] for r in rows})
        sampled = rng.multinomial(len(unique), [1/len(unique)] * len(unique), size=repeats)
        indexes = {g: i for i, g in enumerate(unique)}
        weights *= sampled[:, [indexes[r[axis]] for r in rows]]
    labels = np.array([r["expected"] for r in rows], dtype=bool)
    valid = (weights[:, labels].sum(axis=1) > 0) & (weights[:, ~labels].sum(axis=1) > 0)
    counts = count_grid(rows, GRID, weights[valid])
    selected = GRID[best_indices(counts, GRID)] if valid.any() else np.array([])
    fixed = count_grid(rows, [.5, .72], weights)
    return {"repetitions": repeats, "seed": seed,
            "method": "Independent CV and JD cluster resampling; observation weights are products of cluster counts",
            "warning": "Conditional stability diagnostic on AI labels; percentile ranges are NOT validated confidence intervals for true performance",
            "degenerate_selection_replicates": int((~valid).sum()),
            "selected_thresholds": percentile_summary(selected),
            "selected_threshold_frequency": dict(Counter(str(float(t)) for t in selected)),
            "fixed_threshold_metrics": {
                str(t): {"precision": percentile_summary(ratio(fixed["tp"][i], fixed["tp"][i]+fixed["fp"][i])),
                         "recall": percentile_summary(ratio(fixed["tp"][i], fixed["tp"][i]+fixed["fn"][i])),
                         "f1": percentile_summary(ratio(2*fixed["tp"][i], 2*fixed["tp"][i]+fixed["fp"][i]+fixed["fn"][i]))}
                for i, t in enumerate([.5, .72])}}


def audit(report, repeats=1000, seed=42):
    seen = set()
    for row in report["rows"]:
        if row["id"] in seen:
            raise ValueError("Duplicate cached case")
        seen.add(row["id"])
        if any(type(row[k]) is not bool for k in ("expected", "rule_match", "annotation_valid")):
            raise ValueError("Cached labels/decisions must be booleans")
        score = row["semantic_score"]
        if score is not None and (type(score) not in (int, float) or not np.isfinite(score) or not -1 <= score <= 1):
            raise ValueError("Invalid cached cosine score")
    calibration = [r for r in report["rows"] if r["split"] == "calibration"]
    valid = [r for r in calibration if r["annotation_valid"]]
    fallback = [r for r in valid if r["semantic_score"] is not None]
    no_durations = [r for r in fallback if not re.search(r"\d+[^\n]{0,12}(?:năm|years|tháng|months)", r["requirement"]["name"], re.I)]
    aligned = [{**r, "rule_match": r["same_input_rule_match"], "semantic_score": r["same_input_semantic_score"]}
               for r in valid if r["same_input_semantic_score"] is not None]
    raw_fallback = [r for r in calibration if r["semantic_score"] is not None]
    return {"scope": "No new labels or inference; audit of unconfirmed Gemini calibration labels only",
            "fallback_count": len(fallback), "cv_count": len({r["cv_id"] for r in fallback}),
            "jd_count": len({r["jd_id"] for r in fallback}), "exact_audit": exact_audit(fallback),
            "objectives": {f"F{beta}": optimize(fallback, beta=beta) for beta in (.5, 1, 2)},
            "leave_cv_out": grouped_folds(fallback, ["cv_id"]),
            "leave_jd_out": grouped_folds(fallback, ["jd_id"]),
            "leave_cv_and_jd_out": grouped_folds(fallback, ["cv_id", "jd_id"]),
            "sensitivity": {name: {"n": len(rows), "optimum": optimize(rows)} for name, rows in (
                ("quote_checked_fallback", fallback), ("unfiltered_ai_fallback", raw_fallback),
                ("quote_checked_all_hybrid", valid), ("no_numeric_duration_fallback", no_durations),
                ("same_input_ablation_fallback", aligned))},
            "bootstrap": crossed_bootstrap(fallback, repeats, seed)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=1000)
    args = parser.parse_args()
    if not args.output.resolve().is_relative_to((ROOT / "data/private/results/evaluation").resolve()):
        parser.error("Private audit output must stay in the evaluation directory")
    report = json.loads(args.input.read_text(encoding="utf-8"))
    result = audit(report, args.repeats)
    result["input_sha256"] = hashlib.sha256(args.input.read_bytes()).hexdigest()
    result["script_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    result["numpy_version"] = np.__version__
    result["additional_gemini_requests"] = 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"fallback_count": result["fallback_count"], "exact": result["exact_audit"],
                      "bootstrap_thresholds": result["bootstrap"]["selected_thresholds"]}, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
