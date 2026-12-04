from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest

from src.scoring.evaluation import evaluate, main, prepare_labels
from src.scoring.jd import validate_jd
from src.scoring.rubric import score_cv
from src.scoring.semantic import NullSemanticMatcher


def example():
    jd = {
        "jd_id": "synthetic-evaluation-qa",
        "weights": {"skills": 0.5, "tools": 0.5},
        "requirements": [
            {"id": "sql", "criterion": "skills", "priority": "required", "name": "SQL"},
            {"id": "api", "criterion": "skills", "priority": "preferred", "name": "API testing"},
            {"id": "jira", "criterion": "tools", "priority": "required", "name": "Jira"},
        ],
    }
    labels = prepare_labels(jd, ["synthetic-cv-1"])
    pair = labels["pairs"][0]
    pair["confirmed"] = True
    for item, status in zip(pair["requirements"], ("matched", "not_evidenced", "matched")):
        item["human_status"] = status
        item["human_evidence"] = "Synthetic evidence" if status == "matched" else ""
    predictions = [{
        "document_id": pair["document_id"], "jd_id": pair["jd_id"],
        "active_criteria": ["skills", "tools"],
        "effective_weights": {"skills": 0.5, "tools": 0.5},
        "axis_scores": {"skills": 100, "tools": 0}, "overall_fit_percent": 50,
        "requirement_results": [
            {"id": r["id"], "criterion": r["criterion"], "priority": r["priority"], "status": s}
            for r, s in zip(pair["requirements"], ("matched", "matched", "not_evidenced"))
        ],
    }]
    return jd, labels, predictions


def test_metrics_and_independent_weighted_reference_score():
    _, labels, predictions = example()
    result = evaluate(labels, predictions)
    assert result["overall"] == {"tp": 1, "fp": 1, "fn": 1, "tn": 0,
                                 "precision": 0.5, "recall": 0.5, "f1": 0.5}
    assert result["comparisons"][0]["human_score"] == 85
    assert result["mae"] == 35
    assert result["by_criterion"]["skills"]["mae"] == 30
    assert result["by_criterion"]["tools"]["mae"] == 100
    assert result["by_criterion"]["languages"]["mae"] is None


def test_prepare_hides_predictions_and_does_not_confirm_labels():
    jd, _, _ = example()
    template = prepare_labels(jd, ["cv-1", "cv-2"])
    assert len(template["pairs"]) == 2
    assert all(p["confirmed"] is False for p in template["pairs"])
    assert all(r["human_status"] is None for p in template["pairs"] for r in p["requirements"])


@pytest.mark.parametrize("change", [
    "unconfirmed", "missing_status", "missing_evidence", "missing_pair", "extra_pair",
    "duplicate_pair", "missing_requirement", "duplicate_requirement", "priority", "weight",
    "invalid_score", "negative_weight",
])
def test_rejects_incomplete_or_incompatible_experiments(change):
    _, labels, predictions = example()
    pair = labels["pairs"][0]
    if change == "unconfirmed":
        pair["confirmed"] = False
    elif change == "missing_status":
        pair["requirements"][0]["human_status"] = None
    elif change == "missing_evidence":
        pair["requirements"][0]["human_evidence"] = ""
    elif change == "missing_pair":
        predictions.clear()
    elif change == "extra_pair":
        extra = deepcopy(predictions[0])
        extra["document_id"] = "unexpected"
        predictions.append(extra)
    elif change == "duplicate_pair":
        predictions.append(deepcopy(predictions[0]))
    elif change == "missing_requirement":
        predictions[0]["requirement_results"].pop()
    elif change == "duplicate_requirement":
        predictions[0]["requirement_results"].append(predictions[0]["requirement_results"][0])
    elif change == "priority":
        predictions[0]["requirement_results"][0]["priority"] = "preferred"
    elif change == "weight":
        predictions[0]["effective_weights"]["skills"] = 0.9
    elif change == "invalid_score":
        predictions[0]["overall_fit_percent"] = float("nan")
    elif change == "negative_weight":
        pair["weights"]["skills"] = -1
    with pytest.raises(ValueError):
        evaluate(labels, predictions)


def test_negative_status_difference_is_preserved_without_false_binary_error():
    _, labels, predictions = example()
    pair = labels["pairs"][0]
    for r in pair["requirements"]:
        r["human_status"] = "not_evidenced"
    for r in predictions[0]["requirement_results"]:
        r["status"] = "not_matched"
    predictions[0]["axis_scores"] = {"skills": 0, "tools": 0}
    predictions[0]["overall_fit_percent"] = 0
    result = evaluate(labels, predictions)
    assert result["overall"]["tn"] == 3
    assert result["overall"]["precision"] is None
    assert result["overall"]["recall"] is None
    assert result["overall"]["f1"] is None
    assert len(result["status_disagreements"]) == 3
    assert all(not r["binary_error"] for r in result["status_disagreements"])


def test_single_priority_and_normalized_active_weights():
    _, labels, predictions = example()
    pair = labels["pairs"][0]
    pair["requirements"] = [pair["requirements"][1]]
    pair["requirements"][0]["human_status"] = "matched"
    pair["requirements"][0]["human_evidence"] = "Synthetic API evidence"
    predictions[0]["requirement_results"] = [predictions[0]["requirement_results"][1]]
    predictions[0]["active_criteria"] = ["skills"]
    predictions[0]["effective_weights"] = {"skills": 1.0}
    predictions[0]["axis_scores"] = {"skills": 100}
    predictions[0]["overall_fit_percent"] = 100
    assert evaluate(labels, predictions)["mae"] == 0


@pytest.mark.parametrize("name", ["manual", "api", "automation"])
def test_pilot_jds_work_with_real_scoring_output(name):
    example_dir = Path(__file__).resolve().parents[1] / "examples"
    jd = validate_jd(json.loads((example_dir / "jd" / f"qa-pilot-{name}.json").read_text()))
    cv = json.loads((example_dir / "cv" / "candidate-qa.json").read_text(encoding="utf-8"))
    result = score_cv(cv, jd, semantic_matcher=NullSemanticMatcher())
    labels = prepare_labels(jd, [result["document_id"]])
    pair = labels["pairs"][0]
    pair["confirmed"] = True
    statuses = {r["id"]: r["status"] for r in result["requirement_results"]}
    # Contract/rounding check only. These copied labels are NOT independent gold data.
    for req in pair["requirements"]:
        req["human_status"] = statuses[req["id"]]
        req["human_evidence"] = "Synthetic contract test only"
    report = evaluate(labels, [result])
    assert report["mae"] == 0
    assert all(v["mae"] in (None, 0) for v in report["by_criterion"].values())


def test_multiple_pairs_use_micro_counts_and_mean_absolute_error():
    _, labels, predictions = example()
    pair = deepcopy(labels["pairs"][0])
    pair["document_id"] = "synthetic-cv-2"
    second = deepcopy(predictions[0])
    second["document_id"] = pair["document_id"]
    for req, pred in zip(pair["requirements"], second["requirement_results"]):
        req["human_status"] = pred["status"]
        req["human_evidence"] = "Synthetic evidence"
    labels["pairs"].append(pair)
    predictions.append(second)
    report = evaluate(labels, predictions)
    assert report["pair_count"] == 2
    assert report["requirement_count"] == 6
    assert report["overall"]["precision"] == pytest.approx(3 / 4)
    assert report["overall"]["recall"] == pytest.approx(3 / 4)
    assert report["mae"] == 17.5


def test_cli_writes_summary_and_refuses_overwrite(tmp_path, monkeypatch, capsys):
    _, labels, predictions = example()
    truth_path, result_path, output = (tmp_path / n for n in ("labels.json", "results.json", "summary.json"))
    truth_path.write_text(json.dumps(labels), encoding="utf-8")
    result_path.write_text(json.dumps(predictions), encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["evaluation", "summarize", "--labels", str(truth_path),
                                    "--results", str(result_path), "--output", str(output)])
    assert main() == 0
    assert json.loads(output.read_text())["mae"] == 35
    assert "Synthetic evidence" not in capsys.readouterr().out
    saved = output.read_bytes()
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2
    assert output.read_bytes() == saved
