"""Reproducible local threshold selection on synthetic, task-disjoint QA pairs."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.scoring import rubric  # noqa: E402
from src.scoring.semantic import DEFAULT_SEMANTIC_THRESHOLD, candidate_spans, get_default_semantic_matcher  # noqa: E402

FIXTURE_DIR = REPO_ROOT / "src/scoring/tests/fixtures"
GRID = tuple(i / 1000 for i in range(1001))


def validate_pairs(pairs: list[dict]) -> None:
    ids, groups, texts = set(), {}, {}
    for p in pairs:
        if p["id"] in ids or type(p["expected"]) is not bool:
            raise ValueError("Case ids must be unique and labels must be booleans")
        ids.add(p["id"])
        if p["split"] not in {"development", "holdout"} or p["criterion"] != "skills":
            raise ValueError("This study requires skill pairs with an explicit development/holdout split")
        if p["group"] in groups and groups[p["group"]] != p["split"]:
            raise ValueError("A task group occurs in both development and holdout")
        groups[p["group"]] = p["split"]
        key = (rubric._norm(p["jd"]), rubric._norm(p["cv"]))
        if key in texts:
            raise ValueError("Duplicate phrase pair")
        texts[key] = p["id"]
    for split in ("development", "holdout"):
        if {p["expected"] for p in pairs if p["split"] == split} != {True, False}:
            raise ValueError("Each split needs positive and negative labels")


class TraceMatcher:
    """Observe the real engine's maximum full-precision score after its guards."""
    available = True

    def __init__(self, backend):
        self.backend = backend
        self.best = None
        self.best_pair = None
        self.calls = 0

    def similarity(self, left, right):
        self.calls += 1
        score = self.backend.similarity(left, right)
        if score is not None:
            if not math.isfinite(score):
                raise ValueError("Non-finite model similarity")
            if self.best is None or score > self.best:
                self.best, self.best_pair = score, [left, right]
        return score


def collect(pairs: list[dict], backend) -> list[dict]:
    if not backend.available:
        raise RuntimeError("Real local semantic backend unavailable; refusing to report a rules-only run as calibration")
    phrases = set()
    for p in pairs:
        for text in (p["jd"], rubric._canonical_phrase(p["jd"])):
            phrases.add(rubric._norm(text))
        for text in (p["cv"], rubric._canonical_phrase(p["cv"])):
            phrases.update(candidate_spans(rubric._norm(text)))
    backend.warm(sorted(phrases))
    rows = []
    for p in pairs:
        trace = TraceMatcher(backend)
        # Cosine cannot exceed 1. Rules still match; every eligible fallback
        # computes its exact maximum using the production span/alias logic.
        matched, tier, _ = rubric.match_detail(p["jd"], p["cv"], semantic_matcher=trace, semantic_threshold=1.01)
        if trace.calls and trace.best is None:
            raise RuntimeError("Semantic backend returned no usable scores")
        rows.append({**p, "rule_match": matched, "rule_tier": tier,
                     "semantic_score": trace.best, "best_semantic_pair": trace.best_pair,
                     "semantic_calls": trace.calls})
    return rows


def metrics(rows: list[dict], threshold: float | None) -> dict:
    counts = {k: 0 for k in ("tp", "fp", "fn", "tn")}
    errors = []
    for row in rows:
        predicted = row["rule_match"] or (
            threshold is not None and row["semantic_score"] is not None and row["semantic_score"] >= threshold
        )
        label = row["expected"]
        kind = ("tp" if predicted else "fn") if label else ("fp" if predicted else "tn")
        counts[kind] += 1
        if predicted != label:
            errors.append({"id": row["id"], "kind": kind, "rule_match": row["rule_match"],
                           "semantic_score": row["semantic_score"]})
    tp, fp, fn = (counts[k] for k in ("tp", "fp", "fn"))
    return {"n": len(rows), **counts,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
            "errors": errors}


def select_threshold(development_fallback: list[dict], grid=GRID) -> tuple[float, list[dict]]:
    if not development_fallback or {r["expected"] for r in development_fallback} != {True, False}:
        raise ValueError("Threshold selection needs positive and negative development fallback cases")
    sweep = [{"threshold": t, **{k: v for k, v in metrics(development_fallback, t).items() if k != "errors"}}
             for t in grid]
    best = max(sweep, key=lambda r: (r["f1"] or 0, r["precision"] or 0, r["threshold"]))
    return best["threshold"], sweep


def summarize(rows: list[dict], threshold: float) -> dict:
    fallback = [r for r in rows if r["semantic_score"] is not None]
    return {"all_pairs": metrics(rows, threshold), "semantic_fallback": metrics(fallback, threshold),
            "rule_only": metrics(rows, None),
            "fixed_rule_matches": sum(r["rule_match"] for r in rows),
            "blocked_by_rules_or_guards": sum(not r["rule_match"] and r["semantic_score"] is None for r in rows)}


def verify_replay(rows: list[dict], backend, thresholds: set[float]) -> int:
    checks = 0
    for row in rows:
        for threshold in thresholds:
            predicted = row["rule_match"] or (
                row["semantic_score"] is not None and row["semantic_score"] >= threshold
            )
            actual = rubric.match_detail(row["jd"], row["cv"], semantic_matcher=backend,
                                         semantic_threshold=threshold)[0]
            if predicted != actual:
                raise RuntimeError(f"Cached-score replay differs from production for {row['id']}")
            checks += 1
    return checks


def analyze(rows: list[dict]) -> dict:
    dev = [r for r in rows if r["split"] == "development"]
    holdout = [r for r in rows if r["split"] == "holdout"]
    fallback = [r for r in dev if r["semantic_score"] is not None]
    selected, sweep = select_threshold(fallback)
    selected_row = next(r for r in sweep if r["threshold"] == selected)
    tied = [r["threshold"] for r in sweep if (r["f1"], r["precision"]) ==
            (selected_row["f1"], selected_row["precision"])]
    folds = []
    for group in sorted({r["group"] for r in dev}):
        train = [r for r in fallback if r["group"] != group]
        validation = [r for r in dev if r["group"] == group]
        theta, _ = select_threshold(train)
        folds.append({"held_out_group": group, "selected_threshold": theta,
                      "validation": summarize(validation, theta)})
    # Holdout labels do not participate in the selection or the stability folds.
    comparisons = {}
    for theta in sorted({0.50, 0.60, 0.65, 0.70, DEFAULT_SEMANTIC_THRESHOLD, 0.75, 0.80, 0.85, 0.90, selected}):
        comparisons[str(theta)] = {"development": summarize(dev, theta), "holdout": summarize(holdout, theta)}
    return {"selection_rule": "Maximum development fallback F1, ties: higher precision, then higher threshold",
            "grid": {"minimum": 0.0, "maximum": 1.0, "step": 0.001},
            "selected_threshold": selected, "current_default": DEFAULT_SEMANTIC_THRESHOLD,
            "tied_optimal_grid": {"minimum": min(tied), "maximum": max(tied), "count": len(tied)},
            "development_groups": sorted({r["group"] for r in dev}),
            "holdout_groups": sorted({r["group"] for r in holdout}),
            "comparisons": comparisons, "development_sweep": sweep,
            "development_leave_one_group_out": folds}


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def plot_report(result: dict, output: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    sweep = result["development_sweep"]
    for metric, color in (("precision", "#245a81"), ("recall", "#b56826"), ("f1", "#16836c")):
        axes[0].plot([r["threshold"] for r in sweep],
                     [r[metric] if r[metric] is not None else math.nan for r in sweep],
                     label=metric.title(), color=color, linewidth=1.6)
    selected, default = result["selected_threshold"], result["current_default"]
    axes[0].axvline(selected, color="#555555", linestyle="--", label=f"Selected: {selected:.3f}")
    axes[0].axvline(default, color="#a93636", linestyle=":", label=f"Current: {default:.2f}")
    axes[0].set(xlim=(0, 1), ylim=(0, 1.05), xlabel="Semantic cosine threshold", ylabel="Metric",
                title="Development fallback: threshold selection")
    axes[0].legend(fontsize=8)
    for offset, theta, color in ((-0.18, selected, "#16836c"), (0.18, default, "#245a81")):
        metrics_row = result["comparisons"][str(theta)]["holdout"]["all_pairs"]
        values = [metrics_row[k] or 0 for k in ("precision", "recall", "f1")]
        bars = axes[1].bar([i + offset for i in range(3)], values, width=0.34,
                           label=f"Threshold {theta:.3f}", color=color)
        axes[1].bar_label(bars, labels=[f"{v:.1%}" for v in values], fontsize=8)
    axes[1].set(xticks=[0, 1, 2], xticklabels=["Precision", "Recall", "F1"], ylim=(0, 1.05),
                title="Diagnostic holdout: all 48 short-criterion pairs")
    axes[1].legend(fontsize=8)
    for axis in axes:
        axis.spines[["top", "right"]].set_visible(False)
        axis.grid(axis="y", alpha=0.2)
        axis.set_axisbelow(True)
    fig.suptitle("QA semantic threshold study: cached multilingual MiniLM", fontsize=13)
    fig.text(0.5, 0.015, "Synthetic, AI-authored labels; task-disjoint splits. Not real CV/JD accuracy.",
             ha="center", fontsize=9)
    fig.tight_layout(rect=(0, 0.05, 1, 0.95))
    for extension in ("png", "svg"):
        fig.savefig(output.with_suffix(f".{extension}"), dpi=180)
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="Local runtime JSON report path")
    parser.add_argument("--plot", action="store_true", help="Also export PNG/SVG; requires optional matplotlib")
    args = parser.parse_args()
    qa_path = FIXTURE_DIR / "semantic_threshold_terms.json"
    description_path = FIXTURE_DIR / "semantic_threshold_qa.json"
    legacy_path = FIXTURE_DIR / "semantic_benchmark_pairs.json"
    qa = json.loads(qa_path.read_text(encoding="utf-8"))
    validate_pairs(qa["pairs"])
    backend = get_default_semantic_matcher()
    print(f"Loading real backend: {backend.backend_name}", flush=True)
    rows = collect(qa["pairs"], backend)
    print(f"Scored {len(rows)} QA pairs; choosing on development only.", flush=True)
    result = analyze(rows)
    descriptions = json.loads(description_path.read_text(encoding="utf-8"))["pairs"]
    validate_pairs(descriptions)
    description_rows = collect(descriptions, backend)
    result["descriptive_query_sensitivity"] = analyze(description_rows)
    legacy = collect(json.loads(legacy_path.read_text(encoding="utf-8"))["pairs"], backend)
    result["production_replay_checks"] = verify_replay(
        rows + description_rows + legacy, backend,
        {DEFAULT_SEMANTIC_THRESHOLD, result["selected_threshold"]},
    )
    result["legacy_80_exploratory"] = {
        str(t): summarize(legacy, t) for t in sorted({DEFAULT_SEMANTIC_THRESHOLD, result["selected_threshold"]})
    }
    source_paths = [qa_path, description_path, legacy_path, Path(__file__), Path(rubric.__file__),
                    REPO_ROOT / "src/scoring/semantic.py", REPO_ROOT / "data/rubrics/matching-aliases.json"]
    cache = Path(backend._cache_dir)
    model_files = [p for p in cache.rglob("*") if p.is_file() and
                   "paraphrase-multilingual" in str(p) and p.suffix in {".onnx", ".json", ".model"}]
    if not any(p.suffix == ".onnx" for p in model_files):
        raise RuntimeError("Cannot fingerprint the cached ONNX model")
    result.update({"scope": "AI-authored synthetic phrase pairs; not human-confirmed CV/JD test accuracy",
                   "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                   "backend": backend.backend_name,
                   "python_version": sys.version.split()[0],
                   "versions": {name: version(name) for name in ("fastembed", "onnxruntime", "numpy")},
                   "hashes": {str(p.relative_to(REPO_ROOT)): sha256(p) for p in source_paths},
                   "model_hashes": {str(p.relative_to(cache)): sha256(p) for p in sorted(model_files)},
                   "qa_rows": rows, "description_rows": description_rows, "legacy_rows": legacy})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.plot:
        plot_report(result, args.output.with_name("threshold-curve"))
    print(json.dumps({"selected_threshold": result["selected_threshold"], "report": str(args.output),
                      "selected_results": {
                          split: {k: v for k, v in summary["all_pairs"].items() if k != "errors"}
                          for split, summary in result["comparisons"][str(result["selected_threshold"])].items()
                      }},
                     ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
