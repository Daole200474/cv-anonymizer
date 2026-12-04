"""Synthetic checks for the JD evaluation protocol, without an API call."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from jd_extraction.evaluation import contains, evaluate_case, fold, maximum_matching  # noqa: E402


def atom(name="Python", **extra):
    return {"id": "gold-python", "kind": "technical", "priority": "required",
            "groups": [[name]], "attributes": {}, **extra}


def test_duplicate_outputs_reduce_precision_without_inflating_recall():
    reference = {"atoms": [atom()]}
    jd = {"requirements": [
        {"id": "a", "criterion": "tools", "priority": "required", "name": "Python"},
        {"id": "b", "criterion": "skills", "priority": "required", "name": "Python"},
    ]}
    result = evaluate_case(reference, jd)
    assert result["strict_precision"] == 0.5
    assert result["strict_recall"] == 1
    assert len(result["unmatched_outputs"]) == 1


def test_combined_skill_row_cannot_count_as_multiple_correct_requirements():
    reference = {"atoms": [atom(), atom("SQL", id="gold-sql")]}
    jd = {"requirements": [{"id": "combined", "criterion": "tools", "priority": "required",
                            "name": "Python and SQL"}]}
    result = evaluate_case(reference, jd)
    assert result["content_coverage"] == 1
    assert result["strict_recall"] == 0.5
    assert result["true_positive"] == 1


def test_wrong_priority_and_wrong_years_cannot_pass_strict_matching():
    reference = {"atoms": [atom(kind="experience", groups=[], attributes={"minimum_years": 3})]}
    for priority, years in [("preferred", 3), ("required", 5)]:
        jd = {"requirements": [{"id": "a", "criterion": "experience", "name": "Backend",
                                "priority": priority, "minimum_years": years}]}
        result = evaluate_case(reference, jd)
        assert result["content_coverage"] == 1
        assert result["strict_f1"] == 0


def test_choice_group_must_preserve_every_option_and_its_minimum_count():
    reference = {"atoms": [atom("Python", attributes={
        "minimum_matches": 1, "alternatives": ["Python", "Java"],
    })]}
    jd = {"requirements": [{"id": "a", "criterion": "tools", "priority": "required",
                            "name": "Python", "alternatives": ["Python"], "minimum_matches": 1}]}
    assert evaluate_case(reference, jd)["strict_f1"] == 0
    jd["requirements"][0]["alternatives"].append("Java")
    assert evaluate_case(reference, jd)["strict_f1"] == 1


def test_matching_does_not_confuse_java_with_javascript_or_discard_c_plus_plus():
    assert not contains(fold("JavaScript"), "Java")
    assert contains(fold("Skills: C++, C# and .NET"), "C++")
    assert contains(fold("Kỹ năng phân tích"), "kỹ năng phân tích")


def test_maximum_matching_handles_overlapping_aliases_without_greedy_loss():
    assert len(maximum_matching([[0, 1], [0]])) == 2


def test_manual_translation_override_keeps_structural_checks():
    reference = {"atoms": [atom("problem solving", kind="review")]}
    jd = {"review_requirements": [{"id": "r", "priority": "required", "text": "Giải quyết vấn đề"}]}
    overrides = {"r": {"gold_ids": ["gold-python"]}}
    assert evaluate_case(reference, jd, overrides)["strict_f1"] == 1
    jd["review_requirements"][0]["priority"] = "preferred"
    assert evaluate_case(reference, jd, overrides)["strict_f1"] == 0


def test_environment_only_mode_does_not_search_for_dotenv(monkeypatch):
    from src.common.key_rotator import _auto_load_env

    monkeypatch.setenv("LLM_ENV_ONLY", "1")

    def deny_filesystem():
        raise AssertionError("Environment-only evaluation must not search for .env")

    monkeypatch.setattr(Path, "cwd", deny_filesystem)
    _auto_load_env()


def test_same_years_in_wrong_technology_cannot_pass_experience_evaluation():
    reference = {"atoms": [atom("Python", kind="experience", attributes={"minimum_years": 3})]}
    jd = {"requirements": [{"id": "java", "criterion": "experience", "name": "Java development",
                            "priority": "required", "minimum_years": 3}]}
    assert evaluate_case(reference, jd)["strict_f1"] == 0
    assert evaluate_case(reference, jd)["content_coverage"] == 0
