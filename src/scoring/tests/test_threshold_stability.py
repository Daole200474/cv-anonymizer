import numpy as np
import pytest

from src.scoring.scripts.audit_threshold_stability import (
    audit, count_grid, crossed_bootstrap, exact_audit, grouped_folds, optimize,
)


def row(identifier, positive, score, cv="c", jd="j"):
    return {"id": identifier, "expected": positive, "semantic_score": score, "rule_match": False,
            "annotation_valid": True, "split": "calibration", "cv_id": cv, "jd_id": jd,
            "same_input_rule_match": False, "same_input_semantic_score": score,
            "requirement": {"name": "Synthetic testing skill"}}


def test_exact_search_finds_the_entire_equivalent_interval():
    rows = [row("p", True, .500666), row("n", False, .496412), row("n2", False, .9)]
    result = exact_audit(rows)
    assert result["exact_optimum"]["threshold"] == .500666
    assert result["equivalent_interval"] == {"lower": .496412, "lower_inclusive": False, "upper_inclusive": .500666}
    assert result["attainable_decision_patterns"] == 4
    assert optimize(rows, [.5])["f_beta"] == result["exact_optimum"]["f_beta"]


def test_weighted_confusion_matches_hand_counts_and_includes_the_boundary():
    rows = [row("p", True, .5), row("n", False, .4)]
    counts = count_grid(rows, [.5], [[3, 2]])
    assert {k: float(v[0, 0]) for k, v in counts.items()} == {"tp": 3, "fp": 0, "fn": 0, "tn": 2}
    with pytest.raises(ValueError, match="weights"):
        count_grid(rows, [.5], [[-1, 2]])


def test_two_way_folds_remove_both_shared_cv_and_shared_jd():
    rows = [row(f"{i}-{j}", (i+j) % 2 == 0, .8 if (i+j) % 2 == 0 else .4, f"c{i}", f"j{j}")
            for i in range(4) for j in range(4)]
    result = grouped_folds(rows, ["cv_id", "jd_id"])
    assert result["coverage"] == 16
    assert all(f["train_count"] == 9 and f["test_count"] == 1 for f in result["folds"])
    assert result["out_of_fold_counts"]["fp"] == 0
    assert result["out_of_fold_counts"]["fn"] == 0


def test_crossed_bootstrap_keeps_single_cluster_observations_together():
    rows = [row("p", True, .8), row("n", False, .8)]
    first = crossed_bootstrap(rows, repeats=20)
    assert first == crossed_bootstrap(rows, repeats=20)
    summary = first["fixed_threshold_metrics"]["0.5"]["precision"]
    assert summary["minimum"] == summary["maximum"] == .5
    assert first["degenerate_selection_replicates"] == 0


def test_single_class_data_has_no_claimed_optimum():
    assert optimize([row("p", True, .8)]) is None
    with pytest.raises(ValueError):
        crossed_bootstrap([], repeats=20)


@pytest.mark.parametrize("bad", ["false", 1, None])
def test_untyped_cached_labels_cannot_silently_change_truth(bad):
    rows = [row("p", True, .8), row("n", False, .4)]
    rows[0]["expected"] = bad
    with pytest.raises(ValueError, match="booleans"):
        audit({"rows": rows}, repeats=10)


def test_non_finite_scores_are_rejected_before_bootstrap():
    rows = [row("p", True, np.nan), row("n", False, .4)]
    with pytest.raises(ValueError, match="cosine"):
        audit({"rows": rows}, repeats=10)
