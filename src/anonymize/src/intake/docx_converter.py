from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys


class DocxConversionError(Exception):
    """Raised when converting a docx to pdf fails."""
    pass


_WINDOWS_COM_WORKER = """
import sys
from pathlib import Path

try:
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    word = None
    try:
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        doc = word.Documents.Open(str(Path(sys.argv[1]).resolve()), ReadOnly=True)
        doc.SaveAs(str(Path(sys.argv[2]).resolve()), FileFormat=17)
        doc.Close(False)
    finally:
        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass
except Exception as e:
    sys.stderr.write(str(e))
    sys.exit(1)
"""


def convert_docx_to_pdf(docx_path: Path, output_pdf_path: Path, timeout: int = 45) -> Path:
    """Convert a .docx file to a .pdf file using MS Word COM (isolated process), docx2pdf, or LibreOffice."""
    docx_path = docx_path.resolve()
    output_pdf_path = output_pdf_path.resolve()
    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. On Windows with MS Word, run in isolated subprocess to prevent COM signal leaks
    if sys.platform == "win32":
        try:
            subprocess.run(
                [sys.executable, "-c", _WINDOWS_COM_WORKER, str(docx_path), str(output_pdf_path)],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if output_pdf_path.is_file() and output_pdf_path.stat().st_size > 0:
                return output_pdf_path
        except Exception:
            pass

    # 2. Try docx2pdf fallback
    try:
        from docx2pdf import convert
        convert(str(docx_path), str(output_pdf_path))
        if output_pdf_path.is_file() and output_pdf_path.stat().st_size > 0:
            return output_pdf_path
    except Exception:
        pass

    # 3. Try libreoffice / soffice CLI if installed (Linux / headless)
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        try:
            subprocess.run(
                [soffice, "--headless", "--convert-to", "pdf", str(docx_path), "--outdir", str(output_pdf_path.parent)],
                capture_output=True,
                timeout=timeout,
                check=False,
            )
            default_out = output_pdf_path.parent / f"{docx_path.stem}.pdf"
            if default_out.is_file() and default_out != output_pdf_path:
                shutil.move(str(default_out), str(output_pdf_path))
            if output_pdf_path.is_file() and output_pdf_path.stat().st_size > 0:
                return output_pdf_path
        except Exception:
            pass

    raise DocxConversionError("DOCX_CONVERTER_UNAVAILABLE: Microsoft Word or LibreOffice is required to convert .docx to .pdf")


def check_docx_pdf_drift(docx_path: Path, pdf_path: Path) -> dict[str, Any]:
    """Compare normalized token counts (multiset/Counter) between source DOCX and converted PDF.

    Computes missing_rate for text tokens and strict missing_rate for numeric tokens.
    Returns:
        dict with missing_rate_words, missing_rate_digits, is_valid, and risk_flags.
    """
    import re
    import unicodedata
    from collections import Counter
    from typing import Any

    try:
        import docx
        from ..extractors.docx import _body_pieces
        doc = docx.Document(str(docx_path))
        docx_text = "\n".join(_body_pieces(doc))
    except Exception:
        docx_text = ""

    try:
        import pymupdf
        pdf_doc = pymupdf.open(str(pdf_path))
        pdf_text = "\n".join(page.get_text() for page in pdf_doc)
        pdf_doc.close()
    except Exception:
        pdf_text = ""

    def _tokenize(text: str) -> list[str]:
        norm = unicodedata.normalize("NFC", text).casefold()
        return re.findall(r"\w+", norm)

    docx_tokens = _tokenize(docx_text)
    pdf_tokens = _tokenize(pdf_text)

    docx_counter = Counter(docx_tokens)
    pdf_counter = Counter(pdf_tokens)

    docx_num_counter = Counter({t: c for t, c in docx_counter.items() if any(ch.isdigit() for ch in t)})
    docx_word_counter = Counter({t: c for t, c in docx_counter.items() if not any(ch.isdigit() for ch in t)})

    total_words = sum(docx_word_counter.values())
    missing_words = sum(max(0, count - pdf_counter.get(t, 0)) for t, count in docx_word_counter.items())
    missing_rate_words = missing_words / total_words if total_words > 0 else 0.0

    total_digits = sum(docx_num_counter.values())
    missing_digits = sum(max(0, count - pdf_counter.get(t, 0)) for t, count in docx_num_counter.items())
    missing_rate_digits = missing_digits / total_digits if total_digits > 0 else 0.0

    risk_flags: list[str] = []
    if missing_rate_words > 0.05:
        risk_flags.append("DOCX_CONVERSION_TEXT_DRIFT")
    if missing_rate_digits > 0.0:
        risk_flags.append("DOCX_CONVERSION_NUMERIC_DRIFT")

    return {
        "missing_rate_words": round(missing_rate_words, 4),
        "missing_rate_digits": round(missing_rate_digits, 4),
        "is_valid": len(risk_flags) == 0,
        "risk_flags": risk_flags,
    }

