"""
Extract plain text from PDF / DOCX / TXT / MD files.
Raises FileExtractError on failure.
"""
import io
import logging
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

log = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
MAX_TEXT_CHARS = 2_000_000  # hard cap


class FileExtractError(Exception):
    pass


def extract_text(filename: str, data: bytes) -> str:
    """
    Return plain text extracted from the uploaded file.
    Raises FileExtractError on unsupported/failed extraction.
    """
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise FileExtractError(
            f"Unsupported file type '{ext}'. Allowed: {sorted(SUPPORTED_EXTENSIONS)}"
        )

    if not data:
        raise FileExtractError("File is empty.")

    try:
        if ext == ".pdf":
            text = _extract_pdf(data)
        elif ext == ".docx":
            text = _extract_docx(data)
        else:
            text = _extract_txt(data)
    except FileExtractError:
        raise
    except Exception as exc:
        log.exception("Extraction failed for %s", filename)
        raise FileExtractError(f"Extraction failed: {exc}") from exc

    text = _normalise(text)
    if not text.strip():
        raise FileExtractError("No readable text found in file (maybe scanned/image PDF).")

    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS]
        log.warning("Truncated text at %d chars", MAX_TEXT_CHARS)

    return text


def _extract_pdf(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    parts = []
    for i, page in enumerate(reader.pages):
        try:
            t = page.extract_text() or ""
        except Exception as exc:
            log.warning("PDF page %d extract error: %s", i, exc)
            t = ""
        if t.strip():
            parts.append(t)
    return "\n\n".join(parts)


def _extract_docx(data: bytes) -> str:
    doc = DocxDocument(io.BytesIO(data))
    parts = []
    for para in doc.paragraphs:
        if para.text.strip():
            parts.append(para.text)
    # Also tables
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def _extract_txt(data: bytes) -> str:
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise FileExtractError("Could not decode text file (try UTF-8).")


def _normalise(text: str) -> str:
    """Collapse excessive whitespace while keeping paragraph breaks."""
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        lines.append(stripped)
    # Collapse 3+ consecutive blank lines into 1
    out = []
    blanks = 0
    for line in lines:
        if line == "":
            blanks += 1
            if blanks <= 1:
                out.append("")
        else:
            blanks = 0
            out.append(line)
    return "\n".join(out).strip()
