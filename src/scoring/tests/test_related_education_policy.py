"""Project-specific acceptance of Project Management for open IT-major JDs."""
from copy import deepcopy

import pytest

from src.scoring.rubric import score_cv
from src.scoring.semantic import MappingSemanticMatcher, NullSemanticMatcher
from test_scoring import cv, jd


def education_jd(major, degree="Bachelor"):
    contract = jd()
    contract["requirements"] = [{"id": "education", "criterion": "education", "priority": "required",
                                 "degree": degree, "major": major}]
    return contract


@pytest.mark.parametrize("major,accepted", [
    ("Công nghệ Thông tin, Hệ thống thông tin hoặc lĩnh vực liên quan", True),
    ("Công nghệ thông tin hoặc các ngành liên quan", True),
    ("Information Technology or a related field", True),
    ("Computer Science and related disciplines", True),
    ("Information Technology", False),
    ("Information Systems", False),
    ("Accounting or a related field", False),
    ("Project Management", True),
])
def test_project_management_is_accepted_only_by_explicit_major_or_open_it_policy(major, accepted):
    candidate = cv()
    candidate["education"] = [{"degree": "Bachelor", "major": "Project Management", "start_year": 2019, "end_year": 2023}]
    before = deepcopy(candidate)
    row = score_cv(candidate, education_jd(major), semantic_matcher=NullSemanticMatcher())["requirement_results"][0]
    assert (row["status"] == "matched") is accepted
    assert candidate == before
    if accepted and major != "Project Management":
        proof = next(e for e in row["evidence"] if e["path"] == "education[0].major")
        assert proof["match_tier"] == "related_education_policy"
        assert proof["value"] == "project management"


@pytest.mark.parametrize("degree,major,accepted", [
    ("Bachelor", "Quản lý dự án", True),
    ("Master", "Project Management", True),
    ("College", "Project Management", False),
    ("Bachelor", "Accounting", False),
])
def test_related_field_policy_still_requires_the_correct_degree_and_major(degree, major, accepted):
    candidate = cv()
    candidate["education"] = [{"degree": degree, "major": major}]
    row = score_cv(candidate, education_jd("Information Technology or a related field"),
                   semantic_matcher=NullSemanticMatcher())["requirement_results"][0]
    assert (row["status"] == "matched") is accepted


def test_semantic_similarity_cannot_open_a_strict_it_major_requirement():
    candidate = cv()
    candidate["education"] = [{"degree": "Bachelor", "major": "Project Management"}]
    matcher = MappingSemanticMatcher({("Information Technology", "Project Management"): 1,
                                      ("Information Technology", "Bachelor Project Management"): 1})
    result = score_cv(candidate, education_jd("Information Technology"), semantic_matcher=matcher)
    assert result["requirement_results"][0]["status"] != "matched"


def test_a_lower_project_management_degree_cannot_borrow_a_higher_unrelated_degree():
    candidate = cv()
    candidate["education"] = [{"degree": "College", "major": "Project Management"},
                               {"degree": "Bachelor", "major": "Accounting"}]
    row = score_cv(candidate, education_jd("Information Technology or a related field"),
                   semantic_matcher=NullSemanticMatcher())["requirement_results"][0]
    assert row["status"] != "matched"
