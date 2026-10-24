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
            res = subprocess.run(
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

