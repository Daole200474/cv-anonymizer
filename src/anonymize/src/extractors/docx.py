from __future__ import annotations

from io import BytesIO
from pathlib import Path

from ..models import ExtractedBlock
from .errors import ExtractionError
from .ocr import run_local_ocr


def _paragraph_text(paragraph) -> str:
    try:
        text = "".join(node.text or "" for node in paragraph._p.xpath(".//w:t")).strip()
        return text or paragraph.text.strip()
    except Exception:
        return paragraph.text.strip()


def _table_text(table) -> list[str]:
    rows: list[str] = []
    for row in table.rows:
        cells: list[str] = []
        for cell in row.cells:
            values = [_paragraph_text(item) for item in cell.paragraphs]
            for nested in cell.tables:
                values.extend(_table_text(nested))
            cells.append(" ".join(value for value in values if value))
        if any(cells):
            rows.append(" | ".join(cells))
    return rows


def _body_pieces(parent) -> list[str]:
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    element = getattr(parent, "element", getattr(parent, "_element", None))
    if element is None:
        return []
    if hasattr(element, "body"):
        element = element.body
    output: list[str] = []
    for child in element.iterchildren():
        if isinstance(child, CT_P):
            value = _paragraph_text(Paragraph(child, parent))
            if value:
                output.append(value)
        elif isinstance(child, CT_Tbl):
            output.extend(_table_text(Table(child, parent)))
    return output


def _embedded_image_blocks(document, languages: str) -> list[ExtractedBlock]:
    try:
        from PIL import Image
    except ImportError:
        return [ExtractedBlock(page=1, block_type="embedded_media", text="", extraction_method="unreadable_media")]
    blocks: list[ExtractedBlock] = []
    seen: set[str] = set()
    parts = [document.part] + [section.header.part for section in document.sections] + [section.footer.part for section in document.sections]
    for part in parts:
        for relation in part.rels.values():
            if not relation.reltype.endswith("/image") or relation.rId in seen:
                continue
            seen.add(relation.rId)
            try:
                result = run_local_ocr(Image.open(BytesIO(relation.target_part.blob)), languages)
                blocks.append(ExtractedBlock(page=1, block_type="embedded_image", text=result.text, extraction_method="docx_embedded_ocr", quality=result.quality))
            except (ExtractionError, OSError, ValueError):
                blocks.append(ExtractedBlock(page=1, block_type="embedded_media", text="", extraction_method="unreadable_media"))
    return blocks


def extract_docx(path: Path, languages: str = "vie+eng") -> list[ExtractedBlock]:
    try:
        from docx import Document
    except ImportError as exc:
        raise ExtractionError("DOCX_ENGINE_UNAVAILABLE") from exc
    try:
        document = Document(path)
    except Exception as exc:
        raise ExtractionError("DOCX_OPEN_FAILED") from exc
    pieces = _body_pieces(document)
    for section in document.sections:
        pieces.extend(_body_pieces(section.header))
        pieces.extend(_body_pieces(section.footer))
    blocks = [ExtractedBlock(page=1, block_type="docx_text", text="\n".join(pieces), extraction_method="docx_text", quality=1.0)]
    blocks.extend(_embedded_image_blocks(document, languages))
    return blocks
