"""Synthetic coverage/provenance checks, with no network or private JD source."""
import sys
from pathlib import Path

import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from jd_extraction.ledger import extract_qualification_ledger  # noqa: E402
from jd_extraction.parser import _requirement_section_lines, sanitize_jd_text_for_llm  # noqa: E402


def test_neutral_qualification_subsections_preserve_parent_priority():
    text = "Requirements\nTechnical Skill:\n- Python.\nPreferred\nExperience:\n- Cloud platforms."
    assert _requirement_section_lines(text) == [("required", "- Python."), ("preferred", "- Cloud platforms.")]


def test_inline_education_is_not_lost_before_the_main_qualification_heading():
    text = "Học vấn: Đại học trở lên\nYêu cầu\n- API Testing."
    assert _requirement_section_lines(text)[0] == ("required", "Học vấn: Đại học trở lên")


def test_additional_information_is_not_sent_as_a_qualification():
    text = "Requirements\nPython.\nAdditional Information\nMonthly internship allowance."
    filtered = sanitize_jd_text_for_llm(text)
    assert "allowance" not in filtered
    assert _requirement_section_lines(filtered) == [("required", "Python.")]


def test_nested_qualification_list_keeps_its_parent_and_following_required_items():
    text = """### Requirements
- Completed college degree in:
  - Computer Science
  - Information Systems
- At least 2 years of backend development.
- Databases such as:
  - SQLite
  - MariaDB
- Design RESTful APIs.
- Preferred:
  - Docker.
### Responsibilities
- Maintain products.
"""
    lines = _requirement_section_lines(text)
    assert [priority for priority, _ in lines] == ["required"] * 4 + ["preferred"]
    assert lines[0][1] == "- Completed college degree in:\n- Computer Science\n- Information Systems"
    assert "SQLite" in lines[2][1] and "MariaDB" in lines[2][1]
    assert lines[3][1] == "- Design RESTful APIs."
    assert "Maintain products" not in str(lines)


def test_markdown_links_keep_visible_qualification_text_without_sending_urls():
    text = "Requirements\n- Read documentation in [English](https://example.invalid/jobs).\n- Python."
    filtered = sanitize_jd_text_for_llm(text)
    assert "Read documentation in English." in filtered
    assert "https://" not in filtered
    assert len(_requirement_section_lines(filtered)) == 2


def test_markdown_link_labels_still_pass_through_contact_filtering():
    filtered = sanitize_jd_text_for_llm("Requirements\n- Python.\n- [synthetic@example.invalid](mailto:synthetic@example.invalid)")
    assert "Python" in filtered
    assert "synthetic@" not in filtered


@pytest.mark.parametrize("prefix", ["", "- ", "• "])
def test_pasted_qualification_introductions_do_not_end_required_section(prefix):
    text = ("Yêu cầu\n" + prefix + "Tốt nghiệp Cao đẳng/Đại học các chuyên ngành:\n"
            "Công nghệ thông tin\nKhoa học máy tính\n"
            + prefix + "Có tối thiểu 2 năm kinh nghiệm backend.\n"
            + prefix + "Có kinh nghiệm với các hệ quản trị cơ sở dữ liệu như:\n"
            "MySQL\nPostgreSQL\n"
            + prefix + "Hiểu rõ RESTful API.\nƯu tiên:\nGit.\nQuyền lợi\nPaid leave.")
    lines = _requirement_section_lines(text)
    assert len(lines) == 5
    assert [priority for priority, _ in lines] == ["required"] * 4 + ["preferred"]
    assert "Khoa học máy tính" in lines[0][1]
    assert "PostgreSQL" in lines[2][1]
    assert "RESTful API" in lines[3][1]
    assert "Paid leave" not in str(lines)


def test_explicit_non_requirement_heading_still_stops_plain_qualification_section():
    text = "Requirements\n- Python.\nAbout the company:\nWe build products."
    assert _requirement_section_lines(text) == [("required", "- Python.")]


def test_every_source_unit_is_processed_across_batch_boundaries_with_local_provenance():
    calls = []
    lines = [("required", f"Synthetic qualification {index}.") for index in range(9)]
    def generate(prompt, response_schema):
        ids = response_schema["required"]
        calls.append(ids)
        return {key: {"disposition": "extracted", "requirements": [
            {"criterion": "skills", "priority": "required", "name": "Python"}],
            "review_requirements": [], "reason": ""} for key in ids}
    result = extract_qualification_ledger({"source": {}, "job_profile": {}}, lines, generate)
    assert [len(ids) for ids in calls] == [4, 4, 1]
    assert len(result["requirements"]) == 9
    assert [item["source_quote"] for item in result["requirements"]] == [line for _, line in lines]
    assert len({item["id"] for item in result["requirements"]}) == 9
    assert result["source"]["qualification_ledger"]["unresolved"] == []


def test_missing_or_invented_unit_is_rejected_instead_of_counted_as_coverage():
    with pytest.raises(ValueError, match="omitted or invented"):
        extract_qualification_ledger({}, [("required", "Python skills.")], lambda *args, **kwargs: {})


def test_empty_qualification_is_recorded_for_review():
    def generate(prompt, response_schema):
        return {key: {"disposition": "review", "requirements": [],
                      "review_requirements": [], "reason": "ambiguous"}
                for key in response_schema["required"]}
    result = extract_qualification_ledger({}, [("required", "Synthetic ambiguous condition.")], generate)
    assert result["source"]["qualification_ledger"]["unresolved"] == ["u001"]
    assert result["uncertain_fields"][0]["reason_code"] == "UNRESOLVED_QUALIFICATION_UNITS"


def test_named_examples_are_preserved_without_becoming_mandatory_alternatives():
    def generate(prompt, response_schema):
        return {"u001": {"disposition": "extracted", "requirements": [
            {"criterion": "tools", "priority": "required", "name": "Relational Database",
             "examples": ["SQLite", "MariaDB"]}], "review_requirements": [], "reason": ""}}
    result = extract_qualification_ledger({}, [("required", "Relational databases such as SQLite or MariaDB.")], generate)
    assert not result["requirements"][0].get("alternatives")
    assert result["source"]["requirement_examples"]["u001-r1"] == ["SQLite", "MariaDB"]


def test_invalid_batch_is_retried_once_and_cannot_silently_drop_qualifications():
    calls = []
    def generate(prompt, response_schema):
        calls.append(prompt)
        if len(calls) == 1:
            return {}
        return {"u001": {"disposition": "extracted", "requirements": [{
            "criterion": "skills", "priority": "required", "name": "Rust"}],
            "review_requirements": [], "reason": ""}}
    result = extract_qualification_ledger({}, [("required", "Rust.")], generate)
    assert len(calls) == 2
    assert "CORRECTION" in calls[1]
    assert len(result["requirements"]) == 1


def test_unbounded_unit_count_is_rejected_without_a_provider_call():
    def forbid(*args, **kwargs):
        raise AssertionError("No provider call permitted beyond the unit budget")
    with pytest.raises(ValueError, match="JD_QUALIFICATION_LIMIT"):
        extract_qualification_ledger({}, [("required", "Rust.")] * 81, forbid)
