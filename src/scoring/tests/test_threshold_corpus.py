from copy import deepcopy
import json
import random

import pytest

from src.scoring.scripts.prepare_threshold_corpus import (
    assignments, balanced_pick, collect_cvs, cv_snapshot, materialize, partition, prepare,
)


def records(n=30):
    return [{"fingerprint": str(i), "role_family": "qa" if i % 2 else "backend"} for i in range(n)]


def test_split_keeps_cv_and_jd_ids_disjoint_and_assignments_unique():
    cvs = partition(records(40), "CV", random.Random(42))
    jds = partition(records(20), "JD", random.Random(43))
    pairs = assignments(cvs, jds, 3, random.Random(44))
    assert len(pairs) == 120
    assert len({p["id"] for p in pairs}) == len(pairs)
    assert len({(p["cv_id"], p["jd_id"]) for p in pairs}) == len(pairs)
    cv_splits, jd_splits = {}, {}
    for pair in pairs:
        cv_splits.setdefault(pair["cv_id"], set()).add(pair["split"])
        jd_splits.setdefault(pair["jd_id"], set()).add(pair["split"])
    assert all(len(s) == 1 for s in [*cv_splits.values(), *jd_splits.values()])


def test_sampler_is_deterministic_without_model_scores_and_keeps_small_roles():
    data = records()
    a = balanced_pick(data, 10, random.Random(42))
    b = balanced_pick(list(reversed(data)), 10, random.Random(42))
    assert a == b
    assert {r["role_family"] for r in a} == {"qa", "backend"}


def test_snapshot_excludes_identity_and_blocked_extraction_fields():
    candidate = {"candidate_profile": {"name": "Synthetic Person", "target_role": {"value": "Manual Tester"}},
                 "skills": {"technical_skills": [{"name": "API Testing"}, {"name": "SQL"}]},
                 "work_experience": [{"company": "Synthetic Company", "role": "QA",
                                      "responsibilities": [{"text": "Prepared test reports"}]}],
                 "uncertain_fields": [{"path": "skills.technical_skills[1]", "scoring_allowed": False}]}
    snapshot = cv_snapshot(candidate)
    text = json.dumps(snapshot)
    assert "Synthetic Person" not in text
    assert "Synthetic Company" not in text
    assert "SQL" not in text
    assert "API Testing" in text


def test_cv_versions_with_the_same_source_id_are_not_independent_samples(tmp_path):
    candidate = {"document_id": "synthetic-id", "candidate_profile": {"target_role": {"value": "QA"}},
                 "skills": {"technical_skills": [{"name": n} for n in ["API Testing", "SQL", "Test Reporting"]]}}
    (tmp_path / "first.json").write_text(json.dumps(candidate), encoding="utf-8")
    version = deepcopy(candidate)
    version["skills"]["technical_skills"].append({"name": "Manual Testing"})
    (tmp_path / "second.json").write_text(json.dumps(version), encoding="utf-8")
    result, excluded = collect_cvs(tmp_path)
    assert len(result) == 1
    assert excluded["duplicates"] == 1


def test_preparation_refuses_to_overwrite_an_existing_experiment(tmp_path):
    with pytest.raises(FileExistsError):
        prepare(tmp_path, tmp_path, tmp_path)


def normalization_example(tmp_path, confirmed):
    (tmp_path / "cv").mkdir()
    (tmp_path / "cv/CV-001.json").write_text('{}', encoding="utf-8")
    (tmp_path / "assignments.json").write_text(json.dumps([
        {"id": "P-0001", "cv_id": "CV-001", "jd_id": "JD-001", "split": "final_test"}
    ]), encoding="utf-8")
    payload = {"jobs": [{"jd_id": "JD-001", "split": "final_test", "confirmed": confirmed,
                         "source_units": [{"id": "q-001", "source_text": "Software testing experience"}],
                         "atomic_requirements": [{"id": "testing", "name": "Software Testing", "criterion": "skills",
                                                  "priority": "required", "source_unit_ids": ["q-001"]}]}]}
    (tmp_path / "jd-normalization.json").write_text(json.dumps(payload), encoding="utf-8")
    return payload


def test_no_labels_are_exported_from_unconfirmed_source_normalization(tmp_path):
    normalization_example(tmp_path, False)
    with pytest.raises(ValueError, match="unconfirmed"):
        materialize(tmp_path)
    assert not (tmp_path / "reviewer-a.jsonl").exists()


def test_normalized_requirements_produce_blank_independent_label_sheets(tmp_path):
    normalization_example(tmp_path, True)
    result = materialize(tmp_path)
    assert result["annotation_cases"] == 1
    for filename in ("reviewer-a.jsonl", "reviewer-b.jsonl"):
        row = json.loads((tmp_path / filename).read_text(encoding="utf-8"))
        assert row["human_status"] is None
        assert row["confirmed"] is False
        assert not any(k in row for k in ("score", "prediction", "semantic_score"))
    with pytest.raises(FileExistsError):
        materialize(tmp_path)


def test_no_source_clause_can_be_silently_lost_before_labeling(tmp_path):
    payload = normalization_example(tmp_path, True)
    payload["jobs"][0]["source_units"].append({"id": "q-002", "source_text": "Write test cases"})
    (tmp_path / "jd-normalization.json").write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="no requirement"):
        materialize(tmp_path)
