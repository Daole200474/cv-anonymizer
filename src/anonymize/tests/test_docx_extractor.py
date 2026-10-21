from docx import Document

from cv_privacy_processor.extractors.docx import extract_docx


def test_docx_keeps_paragraph_and_table_order(tmp_path):
    path = tmp_path / "synthetic.docx"
    document = Document()
    document.add_paragraph("First paragraph")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Left cell"
    table.cell(0, 1).text = "Right cell"
    document.add_paragraph("Last paragraph")
    document.save(path)
    text = extract_docx(path)[0].text
    assert text.index("First paragraph") < text.index("Left cell | Right cell") < text.index("Last paragraph")
