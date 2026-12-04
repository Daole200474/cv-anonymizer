from copy import deepcopy
import json

import pytest

from src.scoring.scripts.audit_alias_evidence import FIXTURE, audit, confusion


def test_alias_metrics_count_false_merges_and_missing_synonyms_separately():
    result = confusion([
        {"expected_alias": True, "prediction": True},
        {"expected_alias": False, "prediction": True},
        {"expected_alias": True, "prediction": False},
        {"expected_alias": False, "prediction": False},
    ], "prediction")
    assert result == {"tp": 1, "fp": 1, "fn": 1, "tn": 1, "precision": 0.5, "recall": 0.5, "f1": 0.5}
    assert confusion([], "prediction")["precision"] is None


def test_suite_membership_does_not_become_a_synonym_label():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["cases"] = [case for case in data["cases"] if case["id"] in {"C01", "C02"}]
    result = audit(data)
    assert result["alias_passed"] == 2
    assert result["direction_passed"] == 2
    assert result["cases"][0]["match_tier"] == "capability_group"


def test_source_linked_cases_have_unique_ids_and_real_source_references():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    result = audit(data)
    assert result["case_count"] == len(data["cases"])
    assert all(source["url"].startswith("https://") and source["locator"] for source in data["sources"].values())


@pytest.mark.parametrize("case_id", ["A05", "A06", "A07", "A08"])
def test_istqb_explicit_synonyms_match_without_broadening_the_testing_level(case_id):
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["cases"] = [case for case in data["cases"] if case["id"] == case_id]
    row = audit(data)["cases"][0]
    assert row["alias_passed"]
    assert row["match_tier"] == "exact_or_alias"


@pytest.mark.parametrize("mutation,message", [("duplicate", "Duplicate"), ("source", "Missing source"), ("label", "boolean")])
def test_invalid_evidence_cannot_silently_enter_the_audit(mutation, message):
    data = deepcopy(json.loads(FIXTURE.read_text(encoding="utf-8")))
    if mutation == "duplicate":
        data["cases"].append(data["cases"][0])
    elif mutation == "source":
        data["cases"][0]["source_ids"] = ["unknown-source"]
    else:
        data["cases"][0]["expected_alias"] = "false"
    with pytest.raises(ValueError, match=message):
        audit(data)
