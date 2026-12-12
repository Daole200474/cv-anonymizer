from __future__ import annotations

import json
from pathlib import Path
import re
import sys

import pymupdf
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from cv_extraction.pipeline.document import (
    SectionClassifier,
    classify_mixed_experience_project_entry,
    extract_blocks,
    extract_document,
    extract_document_canonical,
    extract_directory,
    build_coordinate_section_evidence,
    partition_mixed_experience_project_lines,
    route_experience_project_section,
)
from cv_extraction.contract.schema import normalize_payload, preserve_placeholders, validate_payload
from cv_extraction.contract.timeline import validate_timeline_v2
from cv_extraction.pipeline.stages import extract_coordinate_rules, extract_grid_zone_sections, merge_evidence
from cv_extraction.review.paddle import _bbox, _reading_order
from cv_extraction.review.rule_based import build_layout_review
from cv_extraction.review.semantic import _assign_heading_anchor_fields, build_semantic_field_review
from check_extraction import check_directory


def test_legacy_extraction_imports_remain_available() -> None:
    """Older local scripts can continue using the documented compatibility names."""
    from cv_extraction.extractor import extract_document as legacy_extract_document
    from cv_extraction.schema import validate_payload as legacy_validate_payload

    assert legacy_extract_document is extract_document
    assert legacy_validate_payload is validate_payload


def test_extract_document_matches_sample_contract(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text(
        (60, 70),
        "Software Tester\n"
        "SUMMARY\n"
        "Experienced tester with API testing and SQL.\n"
        "EDUCATION\n"
        "Bachelor of Information Technology\n"
        "GPA: 3.3/4.0\n"
        "SKILLS\n"
        "Postman, Jira, SQL, Manual Testing\n"
        "PROJECTS\n"
        "Library Website\n"
        "Role: Tester",
    )
    document.save(source)
    document.close()

    result = extract_document(source, SectionClassifier(None))
    assert set(result) == {
        "document_id", "extracted_at", "candidate_profile", "skills", "work_experience",
        "personal_projects", "education", "certifications", "awards", "publications", "activities",
    }
    assert result["document_id"] == source.stem
    assert result["candidate_profile"]["summary"]
    assert result["skills"]["technical_skills"] or result["skills"]["tools_and_frameworks"]
    assert result["personal_projects"]
    assert result["education"][0]["gpa"] == {"value": 3.3, "scale": 4.0}
    assert result["education"][0]["degree"] == "Bachelor"


def test_extract_document_accepts_explicit_id_for_neutral_temporary_filename(tmp_path: Path):
    """Object storage may materialize a submission as ``anonymized.pdf``."""
    source = tmp_path / "anonymized.pdf"
    document_id = "12345678-1234-4234-8234-123456789abc"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "SKILLS\nPython")
    document.save(source)
    document.close()

    result = extract_document(
        source,
        SectionClassifier(None),
        document_id=document_id,
    )

    assert result["document_id"] == document_id


def test_coordinate_evidence_keeps_coordinates_and_unassigned_blocks(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "SKILLS\nPython, SQL")
    document.save(source)
    document.close()

    evidence = build_coordinate_section_evidence(source, SectionClassifier(None))

    assert evidence["sections"]["skills"][0]["page"] == 1
    assert len(evidence["sections"]["skills"][0]["bbox"]) == 4


def test_empty_text_layer_is_blocked_with_explicit_ocr_required_status(monkeypatch, tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    document.new_page()
    document.save(source)
    document.close()
    monkeypatch.setattr("cv_extraction.pipeline.document._extract_blocks_pymupdf", lambda _path: [])

    output_dir = tmp_path / "output"
    assert extract_directory(tmp_path, output_dir, reader="pymupdf") == []
    manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["documents"][0]["error_category"] == "OCR_REQUIRED"


def test_placeholder_only_text_layer_without_ocr_is_blocked_as_ocr_required(monkeypatch, tmp_path: Path):
    """Stamped redaction tags alone must not fool the extractor into treating a scan as readable."""
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "[FULL_NAME]\n[EMAIL]\n[+84_PHONE]\n[SCHOOL]")
    document.save(source)
    document.close()
    monkeypatch.setenv("EXTRACT_DISABLE_OCR", "1")

    output_dir = tmp_path / "output"
    assert extract_directory(tmp_path, output_dir, reader="pymupdf") == []
    manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["documents"][0]["error_category"] == "OCR_REQUIRED"


def test_scanned_pdf_with_placeholder_tags_recovers_sections_via_ocr_fallback(monkeypatch, tmp_path: Path):
    """Rasterized anonymized PDFs use local OCR words while preserving native placeholder tags."""
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    raster_doc = pymupdf.open()
    raster_page = raster_doc.new_page(width=595, height=842)
    raster_page.draw_rect(pymupdf.Rect(20, 20, 575, 820), color=(0.9, 0.9, 0.9), fill=(0.97, 0.97, 0.97))
    pix = raster_page.get_pixmap(dpi=72)
    raster_doc.close()

    document = pymupdf.open()
    page = document.new_page(width=595, height=842)
    page.insert_image(pymupdf.Rect(0, 0, 595, 842), pixmap=pix)
    page.insert_text((60, 50), "[FULL_NAME]\n[EMAIL]\n[SCHOOL]")
    document.save(source)
    document.close()

    synthetic_ocr_words = [
        (60.0, 120.0, 110.0, 132.0, "SKILLS", 1001, 101, 1),
        (60.0, 140.0, 110.0, 152.0, "ReactJS,", 1001, 102, 1),
        (115.0, 140.0, 175.0, 152.0, "TypeScript,", 1001, 102, 2),
        (180.0, 140.0, 225.0, 152.0, "Postman", 1001, 102, 3),
        (60.0, 180.0, 130.0, 192.0, "EDUCATION", 1002, 201, 1),
        (60.0, 200.0, 115.0, 212.0, "Bachelor", 1002, 202, 1),
        (120.0, 200.0, 132.0, 212.0, "of", 1002, 202, 2),
        (137.0, 200.0, 190.0, 212.0, "Software", 1002, 202, 3),
        (195.0, 200.0, 265.0, 212.0, "Engineering", 1002, 202, 4),
    ]
    from collections import OrderedDict

    monkeypatch.setattr(
        "cv_extraction.stages.stage_01_coordinate_extraction.ocr_fallback._OCR_WORD_CACHE",
        OrderedDict(),
    )
    monkeypatch.setattr(
        "cv_extraction.stages.stage_01_coordinate_extraction.ocr_fallback._run_tesseract_words_on_page",
        lambda _page, _native: list(synthetic_ocr_words),
    )

    coord = extract_coordinate_rules(source)
    assert "ReactJS, TypeScript, Postman" in coord["sections"]["skills"]["content"]
    assert "Bachelor of Software Engineering" in coord["sections"]["education"]["content"]

    canonical = extract_document_canonical(source, SectionClassifier(None), reader="pymupdf")
    assert canonical["education"][0]["degree"] == "Bachelor"
    tool_names = {item["canonical_name"] for item in canonical["skills"]["tools"]}
    assert "React" in tool_names or "Postman" in tool_names


def test_coordinate_rule_reader_extracts_heading_sections(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "SKILLS\nPython, SQL\nPROJECTS\nTest automation suite")
    document.save(source)
    document.close()

    result = extract_coordinate_rules(source)

    assert "Python, SQL" in result["sections"]["skills"]["content"]
    assert "Test automation suite" in result["sections"]["projects"]["content"]


def test_layout_gemini_blocks_document_when_enrichment_fails(monkeypatch, tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "SKILLS\nPython, SQL")
    document.save(source)
    document.close()
    output = tmp_path / "output"

    monkeypatch.setattr(
        "cv_extraction.pipeline.stages.enrich_payload",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("provider failure")),
    )
    outputs = extract_directory(tmp_path, output)

    assert outputs == []
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["blocked_count"] == 1
    assert not (output / "12345678-1234-4234-8234-123456789abc.json").exists()


def test_extract_document_canonical_matches_contract(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "QA Tester\nSKILLS\nPostman, SQL\nEXPERIENCE\nTester\n2023 - Present")
    document.save(source)
    document.close()

    result = extract_document_canonical(source, SectionClassifier(None))

    assert "schema_version" not in result
    assert "contact" not in result
    assert "projects" in result
    assert validate_timeline_v2(result) == []


def test_layout_review_groups_blocks_and_writes_overlay(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "QA Tester")
    page.insert_text((60, 130), "SKILLS")
    page.insert_text((60, 150), "Python, SQL")
    page.insert_text((60, 220), "EDUCATION")
    page.insert_text((60, 240), "Bachelor of Information Technology")
    document.save(source)
    document.close()

    output = tmp_path / "layout-review"
    summary = build_layout_review(source, output, model_dir=None)

    assert summary["block_count"] >= 3
    assert {"header", "skills", "education"}.issubset(set(summary["fields"]))
    assert (output / "01-layout-blocks.json").is_file()
    assert (output / "02-field-regions.json").is_file()
    assert (output / "03-layout-overlay.html").is_file()
    assert (output / "page-1.png").is_file()


def test_paddle_layout_normalizes_boxes_and_orders_each_page():
    assert _bbox([1, 2, 30, 40]) == {"x0": 1.0, "y0": 2.0, "x1": 30.0, "y1": 40.0}
    regions = [
        {"id": 1, "page": 1, "bbox": {"x0": 60, "y0": 20, "x1": 80, "y1": 40}},
        {"id": 2, "page": 1, "bbox": {"x0": 10, "y0": 20, "x1": 40, "y1": 40}},
        {"id": 3, "page": 2, "bbox": {"x0": 10, "y0": 10, "x1": 40, "y1": 40}},
    ]

    _reading_order(regions)

    assert [item["reading_order"] for item in regions] == [2, 1, 1]


def test_section_classifier_recognizes_expertise_includes_as_skills():
    assert SectionClassifier(None).classify("Expertise includes:") == "skills"
    assert SectionClassifier(None).classify("ABOUT") == "summary"


def test_semantic_layout_maps_text_to_paddle_regions_and_client_project_to_experience(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "SKILLS\nPython, SQL")
    page.insert_text(
        (300, 70), "PROJECTS\nClient contract\n03/2023 - 12/2024\nCustomer\n"
        "Personal capstone project\n01/2022 - 02/2022\n",
    )
    page.insert_text((430, 115), "[CLIENT]")
    page.insert_text((430, 175), "GitHub demo")
    document.save(source)
    document.close()
    output = tmp_path / "layout-review"

    summary = build_semantic_field_review(
        source,
        output,
        pages=[{"page": 1, "width": 893, "height": 1263, "image": "page-1.png", "scale": 1.5}],
        layout_regions=[
            {"id": 1, "page": 1, "bbox": {"x0": 0, "y0": 0, "x1": 450, "y1": 1263}, "confidence": 0.9},
            {"id": 2, "page": 1, "bbox": {"x0": 450, "y0": 0, "x1": 893, "y1": 1263}, "confidence": 0.9},
        ],
        model_dir=None,
    )

    fields = json.loads((output / "05-field-regions.json").read_text(encoding="utf-8"))
    entry_fields = [item for item in fields if item["entry_id"]]
    assert summary["field_region_count"] == 3
    assert [item["field"] for item in entry_fields] == ["experience", "projects"]
    assert entry_fields[0]["source_layout_region_ids"] == [2]
    assert entry_fields[0]["entry_id"]
    assert entry_fields[1]["entry_id"]
    assert (output / "06-field-overlay.html").is_file()


def test_semantic_layout_adds_explicit_fallback_when_no_visual_region_exists(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "SKILLS\nPython, SQL")
    document.save(source)
    document.close()
    regions: list[dict] = []

    build_semantic_field_review(
        source,
        tmp_path / "layout-review",
        pages=[{"page": 1, "width": 893, "height": 1263, "image": "page-1.png", "scale": 1.5}],
        layout_regions=regions,
        model_dir=None,
    )

    blocks = json.loads((tmp_path / "layout-review" / "04-region-text-blocks.json").read_text(encoding="utf-8"))
    assert all(block["source_layout_region_id"] is not None for block in blocks)
    assert {region["layout_type"] for region in regions} == {"text_fallback"}


def test_semantic_layout_uses_one_heading_across_table_label_and_value_columns(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "EDUCATION")
    page.insert_text((60, 100), "Institution")
    page.insert_text((300, 100), "[SCHOOL]")
    document.save(source)
    document.close()
    output = tmp_path / "layout-review"

    build_semantic_field_review(
        source,
        output,
        pages=[{"page": 1, "width": 893, "height": 1263, "image": "page-1.png", "scale": 1.5}],
        layout_regions=[{"id": 1, "page": 1, "bbox": {"x0": 0, "y0": 0, "x1": 893, "y1": 1263}, "confidence": 0.9}],
        model_dir=None,
    )

    blocks = json.loads((output / "04-region-text-blocks.json").read_text(encoding="utf-8"))
    by_text = {block["text"]: block for block in blocks}
    assert by_text["Institution"]["field"] == "education"
    assert by_text["[SCHOOL]"]["field"] == "education"


def test_semantic_layout_promotes_an_unheaded_long_profile_paragraph(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "[FULL_NAME]")
    profile = [
        "Experienced software tester with API testing and SQL validation.",
        "Designs test cases and collaborates closely with developers.",
        "Maintains regression coverage and supports user acceptance testing.",
    ]
    for index, line in enumerate(profile):
        page.insert_text((60, 180 + index * 20), line)
    page.insert_text((60, 350), "EDUCATION")
    page.insert_text((60, 370), "Bachelor degree")
    document.save(source)
    document.close()
    output = tmp_path / "layout-review"

    build_semantic_field_review(
        source,
        output,
        pages=[{"page": 1, "width": 893, "height": 1263, "image": "page-1.png", "scale": 1.5}],
        layout_regions=[{"id": 1, "page": 1, "bbox": {"x0": 0, "y0": 0, "x1": 893, "y1": 1263}, "confidence": 0.9}],
        model_dir=None,
    )

    blocks = json.loads((output / "04-region-text-blocks.json").read_text(encoding="utf-8"))
    assert all(block["field"] == "summary" for block in blocks if block["text"] in profile)


def test_semantic_layout_attaches_full_width_body_text_inside_an_entry(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "PROJECTS")
    page.insert_text((60, 100), "Client contract")
    page.insert_text((60, 120), "03/2023 - 12/2024")
    page.insert_text((60, 140), "Customer [CLIENT]")
    page.insert_text((60, 160), "Detailed implementation description covering the delivered client contract.")
    document.save(source)
    document.close()
    output = tmp_path / "layout-review"

    build_semantic_field_review(
        source,
        output,
        pages=[{"page": 1, "width": 893, "height": 1263, "image": "page-1.png", "scale": 1.5}],
        layout_regions=[{"id": 1, "page": 1, "bbox": {"x0": 0, "y0": 0, "x1": 893, "y1": 1263}, "confidence": 0.9}],
        model_dir=None,
    )

    blocks = json.loads((output / "04-region-text-blocks.json").read_text(encoding="utf-8"))
    description = next(block for block in blocks if block["text"].startswith("Detailed implementation"))
    assert description["field"] == "experience"
    assert description["entry_id"]


def test_grid_zone_review_uses_local_one_two_and_three_lane_grids(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    # Zone 1: one lane at the top of the page.
    page.insert_text((60, 60), "PROFILE")
    page.insert_text((60, 85), "QA tester with API testing and quality assurance experience.")
    # Zone 2: two parallel lanes.
    page.insert_text((60, 180), "EDUCATION")
    page.insert_text((60, 205), "Bachelor degree")
    page.insert_text((280, 180), "SKILLS")
    page.insert_text((280, 205), "Python, SQL")
    # Zone 3: three parallel lanes.
    page.insert_text((40, 330), "CERTIFICATIONS")
    page.insert_text((40, 355), "Testing certificate")
    page.insert_text((230, 330), "LANGUAGES")
    page.insert_text((230, 355), "English")
    page.insert_text((420, 330), "AWARDS")
    page.insert_text((420, 355), "Testing award")
    document.save(source)
    document.close()
    output = tmp_path / "layout-review"

    build_semantic_field_review(
        source,
        output,
        pages=[{"page": 1, "width": 893, "height": 1263, "image": "page-1.png", "scale": 1.5}],
        layout_regions=[{"id": 1, "page": 1, "bbox": {"x0": 0, "y0": 0, "x1": 893, "y1": 1263}, "confidence": 0.9}],
        model_dir=None,
    )

    zones = json.loads((output / "07-grid-zones.json").read_text(encoding="utf-8"))
    assert [zone["lane_count"] for zone in zones] == [1, 2, 3]
    assert all(zone["heading_anchor_ids"] for zone in zones)
    assert (output / "08-grid-zone-field-overlay.html").is_file()


def test_grid_zone_heading_anchor_does_not_claim_a_neighbour_lane(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "EDUCATION")
    page.insert_text((60, 100), "Bachelor degree")
    page.insert_text((300, 70), "SKILLS")
    page.insert_text((300, 100), "Python, SQL")
    document.save(source)
    document.close()
    output = tmp_path / "layout-review"

    build_semantic_field_review(
        source,
        output,
        pages=[{"page": 1, "width": 893, "height": 1263, "image": "page-1.png", "scale": 1.5}],
        layout_regions=[{"id": 1, "page": 1, "bbox": {"x0": 0, "y0": 0, "x1": 893, "y1": 1263}, "confidence": 0.9}],
        model_dir=None,
    )

    html = (output / "08-grid-zone-field-overlay.html").read_text(encoding="utf-8")
    payload = re.search(r"const data=(.*);const host", html).group(1)
    regions = json.loads(payload)["regions"]
    by_field = {region["field"]: region for region in regions}
    assert by_field["education"]["grid_lane_id"] != by_field["skills"]["grid_lane_id"]


def test_grid_zone_overlay_recognizes_review_only_heading_synonyms(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "SCHOOL", fontsize=14, fontname="hebo")
    page.insert_text((60, 100), "Bachelor degree", fontsize=10)
    page.insert_text((300, 70), "KY NANG")
    page.insert_text((300, 100), "Python, SQL")
    document.save(source)
    document.close()
    output = tmp_path / "layout-review"

    build_semantic_field_review(
        source,
        output,
        pages=[{"page": 1, "width": 893, "height": 1263, "image": "page-1.png", "scale": 1.5}],
        layout_regions=[{"id": 1, "page": 1, "bbox": {"x0": 0, "y0": 0, "x1": 893, "y1": 1263}, "confidence": 0.9}],
        model_dir=None,
    )

    html = (output / "08-grid-zone-field-overlay.html").read_text(encoding="utf-8")
    payload = re.search(r"const data=(.*);const host", html).group(1)
    assert {region["field"] for region in json.loads(payload)["regions"]} == {"education", "skills"}


def test_grid_zone_single_lane_only_changes_field_at_the_next_heading(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "SKILLS")
    page.insert_text((60, 95), "Python, SQL")
    page.insert_text((60, 180), "EDUCATION")
    page.insert_text((60, 205), "Bachelor degree")
    document.save(source)
    document.close()
    output = tmp_path / "layout-review"

    build_semantic_field_review(
        source,
        output,
        pages=[{"page": 1, "width": 893, "height": 1263, "image": "page-1.png", "scale": 1.5}],
        layout_regions=[{"id": 1, "page": 1, "bbox": {"x0": 0, "y0": 0, "x1": 893, "y1": 1263}, "confidence": 0.9}],
        model_dir=None,
    )

    html = (output / "08-grid-zone-field-overlay.html").read_text(encoding="utf-8")
    payload = re.search(r"const data=(.*);const host", html).group(1)
    assert [region["field"] for region in json.loads(payload)["regions"]] == ["skills", "education"]


def test_grid_zone_stage_reads_only_explicitly_extractable_labelled_blocks():
    blocks = [
        {
            "id": 1, "page": 1, "bbox": {"x0": 20, "y0": 20, "x1": 100, "y1": 40},
            "text": "SKILLS", "field": "skills", "action": "extract", "is_section_heading": True,
            "grid_zone_id": 1, "grid_lane_id": 1,
        },
        {
            "id": 2, "page": 1, "bbox": {"x0": 20, "y0": 45, "x1": 180, "y1": 65},
            "text": "Python, SQL", "field": "skills", "action": "extract", "is_section_heading": False,
            "grid_zone_id": 1, "grid_lane_id": 1,
        },
        {
            "id": 3, "page": 1, "bbox": {"x0": 20, "y0": 70, "x1": 180, "y1": 90},
            "text": "Private note", "field": "other", "action": "exclude", "is_section_heading": False,
            "grid_zone_id": 1, "grid_lane_id": 1,
        },
    ]

    payload = extract_grid_zone_sections("candidate-1", blocks)

    assert payload["reader"] == "grid_zone"
    assert payload["sections"]["skills"]["content"] == "Python, SQL"
    assert payload["sections"]["skills"]["block_ids"] == [2]
    assert payload["excluded_block_count"] == 2


def test_grid_zone_unanchored_content_is_other(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "Python, SQL, Postman")
    document.save(source)
    document.close()
    output = tmp_path / "layout-review"

    build_semantic_field_review(
        source,
        output,
        pages=[{"page": 1, "width": 893, "height": 1263, "image": "page-1.png", "scale": 1.5}],
        layout_regions=[{"id": 1, "page": 1, "bbox": {"x0": 0, "y0": 0, "x1": 893, "y1": 1263}, "confidence": 0.9}],
        model_dir=None,
    )

    html = (output / "08-grid-zone-field-overlay.html").read_text(encoding="utf-8")
    payload = re.search(r"const data=(.*);const host", html).group(1)
    assert {region["field"] for region in json.loads(payload)["regions"]} == {"other"}


def test_grid_zone_uses_a_vector_divider_as_a_zone_boundary(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "SKILLS")
    page.insert_text((60, 92), "Python, SQL")
    page.draw_line((40, 115), (520, 115), color=(0.3, 0.3, 0.3), width=1)
    page.insert_text((60, 135), "EDUCATION")
    page.insert_text((60, 157), "Bachelor degree")
    document.save(source)
    document.close()
    output = tmp_path / "layout-review"

    build_semantic_field_review(
        source,
        output,
        pages=[{"page": 1, "width": 893, "height": 1263, "image": "page-1.png", "scale": 1.5}],
        layout_regions=[{"id": 1, "page": 1, "bbox": {"x0": 0, "y0": 0, "x1": 893, "y1": 1263}, "confidence": 0.9}],
        model_dir=None,
    )

    zones = json.loads((output / "07-grid-zones.json").read_text(encoding="utf-8"))
    assert len(zones) == 2
    html = (output / "08-grid-zone-field-overlay.html").read_text(encoding="utf-8")
    assert 'id="toggleOverlays"' in html
    assert "overlays-hidden" in html
    assert ".controls{position:fixed" in html
    assert ".legend{position:fixed" in html


def test_grid_zone_assigns_a_date_to_the_nearest_preceding_heading():
    zones = [{
        "id": 1,
        "page": 1,
        "bbox": {"x0": 0, "y0": 0, "x1": 900, "y1": 500},
        "lane_count": 2,
        "lanes": [{"lane": 1, "x0": 0, "x1": 300}, {"lane": 2, "x0": 300, "x1": 900}],
        "heading_anchor_ids": [],
    }]
    heading = {
        "id": 1, "page": 1, "bbox": {"x0": 60, "y0": 60, "x1": 230, "y1": 80},
        "text": "EXPERIENCE", "grid_zone_id": 1, "grid_lane_id": 1,
        "grid_heading_field": "experience", "is_grid_heading_candidate": True,
    }
    date = {
        "id": 2, "page": 1, "bbox": {"x0": 500, "y0": 105, "x1": 680, "y1": 125},
        "text": "01/2024 - Present", "grid_zone_id": 1, "grid_lane_id": 2,
        "grid_heading_field": None, "is_grid_heading_candidate": False,
    }

    _assign_heading_anchor_fields([heading, date], zones, SectionClassifier(None))

    assert date["field"] == "experience"
    assert date["classification_reason"] == "nearest heading anchor for date"


def test_layout_review_keeps_two_column_section_contexts_separate(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "EXPERIENCE")
    page.insert_text((60, 100), "[ORGANIZATION]")
    page.insert_text((300, 70), "SKILLS")
    page.insert_text((300, 100), "Python, SQL")
    document.save(source)
    document.close()

    output = tmp_path / "layout-review"
    build_layout_review(source, output, model_dir=None)

    blocks = json.loads((output / "01-layout-blocks.json").read_text(encoding="utf-8"))
    by_text = {block["text"].strip(): block for block in blocks}
    assert by_text["[ORGANIZATION]"]["field"] == "experience"
    assert by_text["Python, SQL"]["field"] == "skills"
    assert by_text["[ORGANIZATION]"]["column"] != by_text["Python, SQL"]["column"]


def test_layout_review_keeps_three_column_section_contexts_separate(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((30, 70), "EDUCATION")
    page.insert_text((30, 100), "Bachelor degree")
    page.insert_text((230, 70), "SKILLS")
    page.insert_text((230, 100), "Python, SQL")
    page.insert_text((430, 70), "AIMS")
    page.insert_text((430, 100), "Develop testing skills")
    document.save(source)
    document.close()

    output = tmp_path / "layout-review"
    build_layout_review(source, output, model_dir=None)

    blocks = json.loads((output / "01-layout-blocks.json").read_text(encoding="utf-8"))
    by_text = {block["text"].strip(): block for block in blocks}
    assert by_text["Bachelor degree"]["field"] == "education"
    assert by_text["Python, SQL"]["field"] == "skills"
    assert by_text["Develop testing skills"]["field"] == "summary"
    assert len({by_text[text]["column"] for text in ("Bachelor degree", "Python, SQL", "Develop testing skills")}) == 3


def test_layout_review_assigns_hobbies_to_its_own_region(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "SKILLS")
    page.insert_text((60, 90), "Python, SQL")
    page.insert_text((60, 150), "SO THICH")
    page.insert_text((60, 170), "Reading and running")
    document.save(source)
    document.close()

    output = tmp_path / "layout-review"
    build_layout_review(source, output, model_dir=None)

    regions = json.loads((output / "02-field-regions.json").read_text(encoding="utf-8"))
    assert [region["field"] for region in regions] == ["skills", "interests"]


def test_layout_review_routes_known_and_unknown_sections(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 40), "[FULL_NAME]")
    page.insert_text((60, 70), "LANGUAGES")
    page.insert_text((60, 90), "English")
    page.insert_text((60, 150), "REFERENCES")
    page.insert_text((60, 170), "Reference details")
    page.insert_text((60, 230), "ADDITIONAL INFORMATION")
    page.insert_text((60, 250), "Free-form text")
    document.save(source)
    document.close()

    output = tmp_path / "layout-review"
    build_layout_review(source, output, model_dir=None)

    regions = json.loads((output / "02-field-regions.json").read_text(encoding="utf-8"))
    assert [region["field"] for region in regions] == ["header", "languages", "references", "other"]
    assert [region["action"] for region in regions] == ["extract", "extract", "ignore", "exclude"]


def test_layout_review_never_treats_anonymized_placeholders_as_other_headings(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((60, 70), "EXPERIENCE")
    page.insert_text((60, 90), "[ORGANIZATION]")
    page.insert_text((60, 110), "QA Tester Intern")
    document.save(source)
    document.close()

    output = tmp_path / "layout-review"
    build_layout_review(source, output, model_dir=None)

    regions = json.loads((output / "02-field-regions.json").read_text(encoding="utf-8"))
    assert [region["field"] for region in regions] == ["experience"]


def test_mixed_experience_project_entry_rules_prevent_duplicate_projects():
    assert classify_mixed_experience_project_entry("[ORGANIZATION] | QA Tester Intern")[0] == "experience"
    assert classify_mixed_experience_project_entry("Freelance Backend Developer for a client")[0] == "experience"
    assert classify_mixed_experience_project_entry("Personal capstone project with GitHub demo")[0] == "projects"
    assert classify_mixed_experience_project_entry("Personal Projects")[0] == "projects"
    assert classify_mixed_experience_project_entry("Personal project with an API contract")[0] == "projects"
    assert classify_mixed_experience_project_entry("Personal project link [ORGANIZATION]")[0] == "projects"
    assert classify_mixed_experience_project_entry("Personal capstone project for [CLIENT]")[0] == "experience"
    assert classify_mixed_experience_project_entry("Odoo implementation project")[0] == "other"

    experience, projects, other = partition_mixed_experience_project_lines([
        "[ORGANIZATION] | QA Tester Intern",
        "Odoo implementation project",
        "Personal capstone project",
        "GitHub: https://github.com/example/demo",
        "Unscoped note",
    ])

    assert experience == ["[ORGANIZATION] | QA Tester Intern", "Odoo implementation project"]
    assert projects == ["Personal capstone project", "GitHub: https://github.com/example/demo", "Unscoped note"]
    assert other == []


def test_client_evidence_overrides_a_projects_heading(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text(
        (60, 70),
        "PROJECTS\n"
        "Electronic contract\n"
        "QA Tester\n"
        "2023 - 2024\n"
        "Customer\n"
        "[CLIENT]",
    )
    document.save(source)
    document.close()

    assert route_experience_project_section(["Customer", "[CLIENT]"], "projects")[0] == "experience"

    extracted = extract_document(source, SectionClassifier(None))
    assert extracted["work_experience"]
    assert extracted["personal_projects"] == []

    output = tmp_path / "layout-review"
    build_layout_review(source, output, model_dir=None)
    regions = json.loads((output / "02-field-regions.json").read_text(encoding="utf-8"))
    assert [region["field"] for region in regions] == ["experience"]


def test_mixed_section_routes_employment_and_personal_project_to_different_fields(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text(
        (60, 70),
        "WORK EXPERIENCE & PROJECTS\n"
        "[ORGANIZATION] | QA Tester Intern\n"
        "2024 - 2025\n"
        "Odoo implementation project\n"
        "Personal capstone project\n"
        "GitHub: https://github.com/example/demo",
    )
    document.save(source)
    document.close()

    result = extract_document(source, SectionClassifier(None))

    assert result["work_experience"]
    assert "Odoo implementation project" in result["work_experience"][0]["responsibilities"]
    assert result["personal_projects"]
    assert result["personal_projects"][0]["project_name"] == "Personal capstone project"


def test_pymupdf_reader_can_be_selected(monkeypatch, tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    source.write_bytes(b"not parsed by the fake reader")
    monkeypatch.setattr(
        "cv_extraction.pipeline.document._extract_blocks_pymupdf",
        lambda _path: ["EDUCATION", "[SCHOOL]", "GPA: 3.3/4.0"],
    )
    assert extract_blocks(source, reader="pymupdf") == ["EDUCATION", "[SCHOOL]", "GPA: 3.3/4.0"]
    assert extract_blocks(source, reader="auto") == ["EDUCATION", "[SCHOOL]", "GPA: 3.3/4.0"]
    try:
        extract_blocks(source, reader="docling")
    except ValueError as exc:
        assert "Unsupported reader" in str(exc)
    else:
        raise AssertionError("Expected ValueError for removed docling reader")


def test_normalize_payload_repairs_common_llm_shape_errors():
    payload = {
        "document_id": "candidate-1",
        "extracted_at": "2026-11-04T00:00:00Z",
        "candidate_profile": {"target_role": "QA Engineer", "total_years_experience": 3},
        "skills": {"tools_and_frameworks": ["Postman"]},
        "work_experience": [{"company": "[ORGANIZATION]", "start_date": "2023", "end_date": "Present", "is_current": True}],
        "education": [{"institution": "[SCHOOL]", "gpa": 3.3, "start_year": 2020, "end_year": 2024}],
    }
    normalized = normalize_payload(payload, document_id="candidate-1")
    normalized = preserve_placeholders(normalized, "[SCHOOL] [ORGANIZATION]")
    assert "schema_version" not in normalized
    assert "contact" not in normalized
    assert normalized["candidate_profile"]["target_role"]["value"] == "QA Engineer"
    assert normalized["skills"]["tools"][0]["canonical_name"] == "Postman"
    assert normalized["work_experience"][0]["end_date"] is None
    assert normalized["education"][0]["gpa"] == {"value": 3.3, "scale": None}
    assert "[SCHOOL]" not in json.dumps(normalized)
    assert "[ORGANIZATION]" not in json.dumps(normalized)
    assert validate_payload(normalized, "[SCHOOL] [ORGANIZATION]") == []


def test_canonical_contract_rejects_legacy_cv_fields():
    payload = normalize_payload({}, document_id="candidate-legacy")
    payload["schema_version"] = "1.0"
    payload["contact"] = {"name": None}
    errors = validate_payload(payload)
    assert "unexpected_top_level=contact,schema_version" in errors


def test_llm_merge_does_not_erase_baseline_evidence_with_empty_values():
    merged = merge_evidence(
        {"skills": {"technical_skills": ["API testing"]}, "work_experience": [{"role": "Tester"}]},
        {"skills": {"technical_skills": [], "tools": ["Postman"]}, "work_experience": []},
    )
    assert merged["skills"]["technical_skills"] == ["API testing"]
    assert merged["skills"]["tools"] == ["Postman"]
    assert merged["work_experience"] == [{"role": "Tester"}]


def test_normalize_payload_repairs_nested_cv_shapes():
    payload = {
        "candidate_profile": {"total_years_experience": "3 years"},
        "skills": {"tools_and_frameworks": "Postman", "languages": ["English"]},
        "work_experience": [{
            "start_date": "2022/1", "end_date": "Present",
            "projects": [{"project_name": "Booking API", "technology": "Postman"}],
        }],
        "education": [{"start_year": "2020", "end_year": "2024", "gpa": "3.3/4.0"}],
    }
    normalized = normalize_payload(payload, document_id="candidate-2")
    assert normalized["skills"]["tools"][0]["canonical_name"] == "Postman"
    assert normalized["skills"]["languages"][0]["language"] == "English"
    assert normalized["candidate_profile"]["total_years_experience"]["value"] == 3
    assert normalized["work_experience"][0]["start_date"] == "2022-01"
    assert normalized["work_experience"][0]["end_date"] is None
    assert normalized["projects"][0]["label"] == "Booking API"
    assert normalized["projects"][0]["source_type"] == "work"
    assert normalized["education"][0]["gpa"] == {"value": 3.3, "scale": 4.0}


def test_normalize_payload_matches_scoring_sample_shapes():
    payload = {
        "candidate_profile": {"summary": "generated text", "target_role": "Manual Tester", "total_years_experience": 1.5},
        "contact": {"links": {"linkedin": "[PROFILE_URL]"}},
        "skills": {
            "technical_skills": ["Regression test"],
            "tools_and_frameworks": ["Jira Software", "Postman API", "JSON"],
            "languages": ["English"],
            "domain_knowledge": ["CRM"],
            "soft_skills": ["Communication"],
        },
        "work_experience": [{
            "responsibilities": ["Design test cases"],
            "start_date": "2025-03",
            "end_date": "Present",
            "is_current": True,
        }],
        "education": [{"institution": "[SCHOOL]"}],
        "certifications": [{"name": "ISTQB", "year": "2025"}],
        "awards": [{"title": "Có giải thưởng", "year": 2024, "score": 100}],
        "publications": [{"name": "Có công bố khoa học", "year": 2024}],
        "activities": [{"organization": "Club"}],
    }
    normalized = preserve_placeholders(
        normalize_payload(payload, document_id="candidate-3"),
        "[SCHOOL] [ADDRESS] [ORGANIZATION]",
    )
    assert "summary" not in normalized["candidate_profile"]
    assert "contact" not in normalized
    assert [item["canonical_name"] for item in normalized["skills"]["tools"]] == ["Jira", "Postman", "JSON"]
    assert "domain_knowledge" not in normalized["skills"]
    assert "soft_skills" not in normalized["skills"]
    assert normalized["awards"][0]["name"] == "Có giải thưởng"
    assert normalized["awards"][0]["year"] is None
    assert normalized["awards"][0]["score"] is None
    assert normalized["publications"][0]["name"] == "Có công bố khoa học"
    assert normalized["publications"][0]["year"] is None
    assert normalized["work_experience"][0]["responsibilities"] == [{"text": "Design test cases", "lang": None, "evidence_ids": []}]
    assert normalized["work_experience"][0]["employment_type"] is None
    assert normalized["certifications"][0]["year"] == 2025
    assert validate_payload(normalized, "[SCHOOL] [ADDRESS] [ORGANIZATION]") == []


def test_check_directory_ignores_runtime_reports(tmp_path: Path):
    payload = normalize_payload({}, document_id="candidate-1")
    (tmp_path / "candidate-1.json").write_text(json.dumps(payload), encoding="utf-8")
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    (tmp_path / "qa-report-latest.json").write_text("{}", encoding="utf-8")
    report = check_directory(tmp_path)
    assert report["total"] == 1
    assert report["counts"]["FAIL"] == 0


def test_stage01_letter_spaced_headings_and_scaled_ctm_coordinates(tmp_path: Path):
    source = tmp_path / "12345678-1234-4234-8234-123456789abc.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 80), "T E C H   S K I L L S\nPython, ReactJS, PostgreSQL")
    page.insert_text((310, 80), "W O R K   E X P E R I E N C E\nBackend Developer\n03/2023 - Present")
    page.insert_text((310, 180), "P E R S O N A L   P R O J E C T S\nPortfolio Portal")
    doc.save(source)
    doc.close()

    res = extract_coordinate_rules(source)
    assert "Python" in (res["sections"]["skills"]["content"] or "")
    assert "Backend Developer" in (res["sections"]["experience"]["content"] or "")
    assert "Portfolio Portal" in (res["sections"]["projects"]["content"] or "")
    assert res.get("evidence_lines")


def test_date_formats_interval_merging_json_repair_and_coordinate_evidence_linking():
    from cv_extraction.stages.stage_02_gemini_enrichment.enricher import _attach_coordinate_evidence, _json_from_text

    # 1. JSON minor syntax repair (trailing comma + unescaped newline inside string)
    broken_json = '{"document_id": "doc-1", "skills": {"tools": ["ReactJS",]}, "note": "line1\nline2",}'
    repaired = _json_from_text(broken_json)
    assert repaired["document_id"] == "doc-1"

    # 2. MM/YYYY & Month YYYY normalization + overlapping work interval merging
    payload = {
        "candidate_profile": {"target_role": "Backend Engineer", "total_years_experience": {"value": None, "derived": True}},
        "work_experience": [
            {"id": "w1", "role": "Intern", "start_date": "01/2023", "end_date": "06/2023", "is_current": False},
            {"id": "w2", "role": "Junior Dev", "start_date": "Apr 2023", "end_date": "Dec 2023", "is_current": False},
        ],
        "projects": [
            {"id": "p1", "source_type": "work", "work_experience_id": "invalid-id", "label": "Payment Service", "technologies": ["NodeJS", "Postgres"]},
        ],
        "skills": {"technical_skills": ["RESTful API"], "tools": ["ReactJS", "NodeJS"]},
    }
    norm = normalize_payload(payload, document_id="doc-1")
    # Jan 2023 .. Dec 2023 merged = 12 months = 1.0 year (not 6 + 9 = 15 months)
    assert norm["work_experience"][0]["start_date"] == "2023-01"
    assert norm["work_experience"][1]["start_date"] == "2023-04"
    assert norm["candidate_profile"]["total_years_experience"]["value"] == 1.0
    assert {t["canonical_name"] for t in norm["skills"]["tools"]} == {"React", "Node.js"}

    # 3. Coordinate evidence attachment + orphan work_experience_id repair
    det_ev = {
        "evidence_lines": [
            {"id": "ev-1", "section": "skills", "page": 1, "bbox": [40.0, 100.0, 200.0, 112.0], "text": "ReactJS, NodeJS, RESTful API"},
            {"id": "ev-2", "section": "experience", "page": 1, "bbox": [300.0, 120.0, 520.0, 132.0], "text": "Junior Dev (Apr 2023 - Dec 2023) at [ORGANIZATION]"},
            {"id": "ev-3", "section": "projects", "page": 1, "bbox": [300.0, 200.0, 520.0, 212.0], "text": "Payment Service using NodeJS and Postgres"},
        ]
    }
    linked = _attach_coordinate_evidence(norm, det_ev)
    assert linked["projects"][0]["work_experience_id"] == "w1"
    assert len(linked["evidence"]) >= 2
    assert "[ORGANIZATION]" not in json.dumps(linked)
    assert validate_payload(linked, "[ORGANIZATION]") == []


def test_safe_achievement_labels_survive_placeholders_deduplicate_and_exclude_raw_names():
    from cv_extraction.stages.stage_02_gemini_enrichment.enricher import (
        SCHEMA_RULES,
        _attach_coordinate_evidence,
        _recover_safe_achievements,
    )

    assert "Có giải thưởng" in SCHEMA_RULES
    assert "Có công bố khoa học" in SCHEMA_RULES
    assert "Có bản thảo đang xét duyệt" in SCHEMA_RULES
    assert "Có nghiên cứu khoa học" in SCHEMA_RULES

    payload = {
        "awards": [
            {"name": "Có giải thưởng", "year": 2024, "score": 95, "evidence_ids": ["ev-1"]},
            {"name": "Có giải thưởng", "year": 2023, "evidence_ids": ["ev-2"]},
            {"name": "Secret Contest First Prize 2024", "year": 2024, "evidence_ids": ["ev-raw"]},
        ],
        "publications": [
            {"name": "Có công bố khoa học", "year": 2024},
            {"name": "Có công bố khoa học", "year": 2023},
            {"name": "Có bản thảo đang xét duyệt", "year": 2025},
            {"name": "Secret Paper Title IEEE 2024", "year": 2024},
        ],
    }
    normalized = preserve_placeholders(
        normalize_payload(payload, document_id="candidate-safe"),
        "[FULL_NAME]\nCó giải thưởng\nCó công bố khoa học\nCó bản thảo đang xét duyệt",
    )
    assert [item["name"] for item in normalized["awards"]] == ["Có giải thưởng"]
    assert normalized["awards"][0]["year"] is None
    assert normalized["awards"][0]["score"] is None
    assert [item["name"] for item in normalized["publications"]] == [
        "Có công bố khoa học",
        "Có bản thảo đang xét duyệt",
    ]
    assert all(item["year"] is None and item["score"] is None for item in normalized["publications"])
    serialized = json.dumps(normalized, ensure_ascii=False)
    assert "Secret Contest First Prize" not in serialized
    assert "Secret Paper Title" not in serialized
    assert any(u["reason_code"] == "UNANONYMIZED_ACHIEVEMENT_EXCLUDED" for u in normalized["uncertain_fields"])
    assert validate_payload(normalized, "[FULL_NAME] Có giải thưởng") == []

    # Recovery preserves safe labels omitted by Gemini and never leaks raw section lines into evidence[]
    draft = normalize_payload({"awards": [], "publications": []}, document_id="candidate-recover")
    det_ev = {
        "evidence_lines": [
            {"id": "ev-1", "section": "awards", "page": 1, "bbox": [40.0, 200.0, 200.0, 212.0], "text": "Có giải thưởng"},
            {"id": "ev-2", "section": "awards", "page": 1, "bbox": [40.0, 215.0, 260.0, 227.0], "text": "Leaked Unredacted Award Name"},
            {"id": "ev-3", "section": "publications", "page": 1, "bbox": [40.0, 250.0, 240.0, 262.0], "text": "Có nghiên cứu khoa học"},
        ]
    }
    recovered = _recover_safe_achievements(draft, "AWARDS\nCó giải thưởng\nPUBLICATIONS\nCó nghiên cứu khoa học", det_ev)
    linked = _attach_coordinate_evidence(recovered, det_ev)
    assert [item["name"] for item in linked["awards"]] == ["Có giải thưởng"]
    assert [item["name"] for item in linked["publications"]] == ["Có nghiên cứu khoa học"]
    assert linked["awards"][0]["evidence_ids"] == ["ev-1"]
    assert linked["publications"][0]["evidence_ids"] == ["ev-3"]
    assert "Leaked Unredacted Award Name" not in json.dumps(linked, ensure_ascii=False)
    assert validate_payload(linked, "Có giải thưởng") == []


def test_end_to_end_anonymize_to_extract_preserves_safe_labels_without_leaking_titles(tmp_path: Path):
    from cv_extraction.stages.stage_01_coordinate_extraction.reader import extract as stage01_extract
    from cv_extraction.stages.stage_03_contract_validation.contract import validate_canonical_payload
    from cv_privacy_processor.pipeline import create_anonymized_pdf
    from cv_privacy_processor.policy import Policy

    doc_id = "12345678-1234-4234-8234-123456789def"
    raw_pdf = tmp_path / f"{doc_id}.pdf"
    anon_pdf = tmp_path / "anon" / f"{doc_id}.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_htmlbox(
        pymupdf.Rect(50, 50, 540, 400),
        '<div style="font-family:sans-serif;font-size:10pt;line-height:1.4;">'
        "SKILLS<br>"
        "Python, SQL, FastAPI<br>"
        "CÔNG BỐ KHOA HỌC<br>"
        '- A. Synth. "Deep Learning for Automated Screening". Published in IEEE Access, 2024.<br>'
        "DOI: https://doi.org/10.1109/SYNTH.2024.7777<br>"
        '- A. Synth. "Draft Under Peer Review". Submitted to ICML 2025 (under review).<br>'
        "GIẢI THƯỞNG<br>"
        "- Giải Nhất Olympic Tin học Tổng hợp 2024<br>"
        "- Học bổng Xuất sắc Alpha 2023"
        "</div>",
    )
    doc.save(raw_pdf)
    doc.close()

    create_anonymized_pdf(raw_pdf, anon_pdf, Policy(), tmp_path)
    stage01 = stage01_extract(anon_pdf)
    assert stage01["sections"]["publications"]["content"]
    assert stage01["sections"]["awards"]["content"]

    raw_extracted = extract_document(anon_pdf, SectionClassifier(None), document_id=doc_id)
    source_text = "\n".join(extract_blocks(anon_pdf, reader="pymupdf"))
    canonical = validate_canonical_payload(raw_extracted, source_text=source_text, document_id=doc_id, reader="pymupdf")

    assert [item["name"] for item in canonical["awards"]] == [
        "Có giải thưởng trong cuộc thi lập trình", "Có học bổng",
    ]
    assert [item["name"] for item in canonical["publications"]] == [
        "Có công bố khoa học về mô hình học máy",
        "Có bản thảo đang xét duyệt",
    ]
    dumped = json.dumps(canonical, ensure_ascii=False)
    for forbidden in ("Deep Learning for Automated Screening", "IEEE Access", "10.1109/SYNTH.2024.7777", "Draft Under Peer Review", "ICML", "Olympic Tin học", "Alpha"):
        assert forbidden not in dumped
