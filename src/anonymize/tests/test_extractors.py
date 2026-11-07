from pathlib import Path
import pytest
from cv_privacy_processor.extractors.pdf import ExtractionError, extract_pdf, order_text_blocks
from cv_privacy_processor.extractors.layout import analyze_page_layout


def test_invalid_pdf_is_not_parsed(tmp_path: Path):
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-not-valid")
    with pytest.raises(ExtractionError, match="PDF_OPEN_FAILED"):
        extract_pdf(broken, max_pages=2)


def test_text_pdf_extracts_text(tmp_path: Path):
    import pymupdf
    path = tmp_path / "synthetic.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "Synthetic CV skills: Python")
    document.save(path)
    document.close()
    blocks = extract_pdf(path, max_pages=2)
    assert "Python" in blocks[0].text
    assert blocks[0].extraction_method == "pdf_text"


def test_blank_decorated_page_does_not_require_ocr(tmp_path: Path):
    import pymupdf
    path = tmp_path / "decorated-blank.pdf"
    image = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 20, 20), False)
    image.clear_with(0xEEEEEE)
    document = pymupdf.open()
    page = document.new_page()
    page.insert_image(pymupdf.Rect(0, 0, 250, 30), pixmap=image)
    document.save(path)
    document.close()

    blocks = extract_pdf(path, max_pages=2)
    assert any(block.extraction_method == "blank_page" for block in blocks)
    assert not any(block.extraction_method == "ocr_required" for block in blocks)


def test_pure_blank_page_is_marked_as_blank_page(tmp_path: Path):
    import pymupdf
    path = tmp_path / "pure-blank.pdf"
    document = pymupdf.open()
    document.new_page()
    document.save(path)
    document.close()

    blocks = extract_pdf(path, max_pages=2)
    assert len(blocks) == 1
    assert blocks[0].block_type == "blank_page"
    assert blocks[0].extraction_method == "blank_page"


def test_two_column_layout_is_read_by_column_not_interleaved():
    # x0/y0/x1/y1/text... mirrors the part of PyMuPDF's block tuple that is used.
    raw = [
        (40, 100, 180, 110, "left 2", 0, 0),
        (320, 50, 470, 60, "right 1", 1, 0),
        (40, 50, 180, 60, "left 1", 2, 0),
        (320, 100, 470, 110, "right 2", 3, 0),
    ]
    assert [item[4] for item in order_text_blocks(raw, 500)] == ["left 1", "left 2", "right 1", "right 2"]


def test_narrow_label_column_is_not_mistaken_for_two_column_layout():
    raw = [
        (20, 50, 90, 60, "label 1", 0, 0),
        (180, 50, 460, 60, "value 1", 1, 0),
        (20, 100, 90, 110, "label 2", 2, 0),
        (180, 100, 460, 110, "value 2", 3, 0),
        (20, 150, 90, 160, "label 3", 4, 0),
        (180, 150, 460, 160, "value 3", 5, 0),
    ]
    assert [item[4] for item in order_text_blocks(raw, 500)] == ["label 1", "value 1", "label 2", "value 2", "label 3", "value 3"]


def test_layout_analyzer_handles_one_two_and_three_columns_by_band():
    raw = [
        (40, 20, 500, 32, "header", 0, 0),
        (40, 120, 180, 132, "left 1", 1, 0),
        (320, 120, 500, 132, "right 1", 2, 0),
        (40, 145, 180, 157, "left 2", 3, 0),
        (320, 145, 500, 157, "right 2", 4, 0),
        (40, 260, 150, 272, "one 1", 5, 0),
        (220, 260, 330, 272, "two 1", 6, 0),
        (400, 260, 520, 272, "three 1", 7, 0),
        (40, 285, 150, 297, "one 2", 8, 0),
        (220, 285, 330, 297, "two 2", 9, 0),
        (400, 285, 520, 297, "three 2", 10, 0),
    ]
    layout = analyze_page_layout(raw, 600)
    assert [(item.raw[4], item.band, item.column) for item in layout] == [
        ("header", 1, "single"),
        ("left 1", 2, "left"),
        ("left 2", 2, "left"),
        ("right 1", 2, "right"),
        ("right 2", 2, "right"),
        ("one 1", 3, "column_1"),
        ("one 2", 3, "column_1"),
        ("two 1", 3, "column_2"),
        ("two 2", 3, "column_2"),
        ("three 1", 3, "column_3"),
        ("three 2", 3, "column_3"),
    ]
    assert [item.reading_order for item in layout] == list(range(1, 12))
