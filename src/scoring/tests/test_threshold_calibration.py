from copy import deepcopy
import json

import pytest

from src.scoring.scripts.calibrate_semantic_threshold import (
    FIXTURE_DIR, TraceMatcher, analyze, collect, metrics, select_threshold, validate_pairs,
)
from src.scoring.rubric import match_detail
from src.scoring.semantic import MappingSemanticMatcher, NullSemanticMatcher


def row(identifier, score, label, group="task-a", split="development", rule=False):
    return {"id": identifier, "semantic_score": score, "expected": label,
            "rule_match": rule, "group": group, "split": split}


def test_threshold_is_inclusive_and_rule_decisions_do_not_depend_on_it():
    rows = [row("p", 0.72, True), row("n", 0.7199, False),
            row("fixed-error", None, False, rule=True), row("blocked", None, True)]
    result = metrics(rows, 0.72)
    assert [result[k] for k in ("tp", "fp", "fn", "tn")] == [1, 1, 1, 1]
    assert metrics(rows, 1.0)["fp"] == 1
    assert metrics([], 0.72)["precision"] is None


def test_selection_uses_exact_scores_and_conservative_tie_break():
    selected, _ = select_threshold([row("p", 0.80001, True), row("n", 0.6, False)], [0.6, 0.7, 0.8, 0.9])
    assert selected == 0.8


def test_holdout_labels_cannot_change_selected_threshold():
    rows = [row("ap", 0.8, True), row("an", 0.4, False),
            row("bp", 0.9, True, "task-b"), row("bn", 0.5, False, "task-b"),
            row("hp", 0.3, True, "task-c", "holdout"),
            row("hn", 0.95, False, "task-c", "holdout")]
    first = analyze(rows)["selected_threshold"]
    changed = deepcopy(rows)
    for r in changed:
        if r["split"] == "holdout":
            r["expected"] = not r["expected"]
    assert analyze(changed)["selected_threshold"] == first


@pytest.mark.parametrize("name", ["semantic_threshold_qa.json", "semantic_threshold_terms.json"])
def test_study_has_task_disjoint_splits_with_balanced_labels(name):
    pairs = json.loads((FIXTURE_DIR / name).read_text(encoding="utf-8"))["pairs"]
    validate_pairs(pairs)
    assert len(pairs) == 120
    assert sum(p["split"] == "development" for p in pairs) == 72
    assert sum(p["expected"] for p in pairs) == 60
    broken = deepcopy(pairs)
    broken[0]["split"] = "holdout" if broken[0]["split"] == "development" else "development"
    with pytest.raises(ValueError, match="both"):
        validate_pairs(broken)


def test_collect_refuses_a_rules_only_backend():
    with pytest.raises(RuntimeError, match="unavailable"):
        collect([], NullSemanticMatcher())


def test_recorded_score_reproduces_production_decisions_without_rounding():
    backend = MappingSemanticMatcher({("planning experiments", "organizing verification activities"): 0.71996})
    pair = {"id": "probe", "jd": "planning experiments", "cv": "organizing verification activities", "expected": True}
    observed = collect([pair], backend)[0]
    assert observed["semantic_score"] == 0.71996
    for threshold in (0.7, 0.71996, 0.72, 0.9):
        actual = match_detail(pair["jd"], pair["cv"], semantic_matcher=backend, semantic_threshold=threshold)[0]
        assert (metrics([observed], threshold)["tp"] == 1) is actual


def test_bad_numeric_scores_fail_instead_of_silently_biasing_the_sweep():
    backend = MappingSemanticMatcher({("a", "b"): float("nan")})
    with pytest.raises(ValueError, match="Non-finite"):
        TraceMatcher(backend).similarity("a", "b")
