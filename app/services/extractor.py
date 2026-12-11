"""
Text extraction for uploaded documents.

Turns a file on disk into a list of Segments: pieces of text tagged with where
they came from (page, slide or sheet), so chunks can cite an exact location.

Supported: PDF, DOCX, PPTX, XLSX, HTML, and any plain-text format
(txt, md, csv, json, xml, yaml, code, logs, ...). Unknown extensions are
accepted when the content decodes as text.
"""

import csv
import io
import json
import logging
import os
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import List, Optional

logger = logging.getLogger(__name__)


class ExtractionError(Exception):
    """Raised with a user-facing message when a file can't be read."""


@dataclass
class Segment:
    text: str
    kind: Optional[str] = None   # "page" | "slide" | "sheet" | None
    label: Optional[str] = None  # "3", "Q1 Sales", ...


TEXT_EXTENSIONS = {
    ".txt", ".md", ".markdown", ".rst", ".csv", ".tsv", ".json", ".jsonl", ".xml",
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".log", ".tex", ".srt", ".vtt",
    ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".go", ".rs", ".c", ".cpp", ".h",
    ".cs", ".rb", ".php", ".sh", ".sql", ".css", ".scss", ".kt", ".swift",
}
HTML_EXTENSIONS = {".html", ".htm", ".xhtml"}

SUPPORTED_HINT = "PDF, Word (.docx), PowerPoint (.pptx), Excel (.xlsx), HTML, Markdown, CSV, JSON or any text file"


def extract(path: str, filename: str) -> List[Segment]:
    """Extract text segments from a file. Raises ExtractionError on failure."""
    ext = os.path.splitext(filename)[1].lower()
    try:
        if ext == ".pdf":
            segments = _pdf(path)
        elif ext == ".docx":
            segments = _docx(path)
        elif ext == ".pptx":
            segments = _pptx(path)
        elif ext in (".xlsx", ".xlsm"):
            segments = _xlsx(path)
        elif ext in HTML_EXTENSIONS:
            segments = [Segment(_html_to_text(_read_text(path)))]
        elif ext in (".csv", ".tsv"):
            segments = [Segment(_delimited(path, "\t" if ext == ".tsv" else ","))]
        elif ext in (".json",):
            segments = [Segment(_json(path))]
        elif ext in TEXT_EXTENSIONS:
            segments = [Segment(_read_text(path))]
        elif ext in (".doc", ".ppt", ".xls"):
            raise ExtractionError(
                f"Legacy {ext} files aren't supported. Save it as {ext}x and upload again.")
        else:
            segments = [Segment(_sniff_text(path, ext))]
    except ExtractionError:
        raise
    except Exception as e:
        logger.exception(f"Extraction failed for {filename}")
        raise ExtractionError(f"Couldn't read this file ({type(e).__name__}). It may be corrupted or password-protected.")

    segments = [s for s in segments if s.text and s.text.strip()]
    if not segments:
        hint = " It may be a scanned PDF (images only); OCR isn't supported yet." if ext == ".pdf" else ""
        raise ExtractionError(f"No readable text found in this file.{hint}")
    return segments


# ---------------------------------------------------------------- formats

def _pdf(path: str) -> List[Segment]:
    from pypdf import PdfReader
    reader = PdfReader(path)
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception:
            raise ExtractionError("This PDF is password-protected.")
    segments = []
    for i, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception as e:  # one bad page shouldn't sink the whole file
            logger.warning(f"Skipping unreadable PDF page {i}: {e}")
            continue
        segments.append(Segment(text, "page", str(i)))
    return segments


def _docx(path: str) -> List[Segment]:
    import docx
    document = docx.Document(path)
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    return [Segment("\n".join(parts))]


def _pptx(path: str) -> List[Segment]:
    from pptx import Presentation
    deck = Presentation(path)
    segments = []
    for i, slide in enumerate(deck.slides, start=1):
        parts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                parts.append(shape.text_frame.text)
            elif getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    parts.append(" | ".join(c.text for c in row.cells))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            parts.append(slide.notes_slide.notes_text_frame.text)
        segments.append(Segment("\n".join(parts), "slide", str(i)))
    return segments


def _xlsx(path: str) -> List[Segment]:
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    segments = []
    for ws in wb.worksheets:
        rows = []
        for row in ws.iter_rows(values_only=True):
            cells = ["" if v is None else str(v) for v in row]
            if any(c.strip() for c in cells):
                rows.append(" | ".join(cells).rstrip(" |"))
        segments.append(Segment("\n".join(rows), "sheet", ws.title))
    wb.close()
    return segments


def _delimited(path: str, delimiter: str) -> str:
    text = _read_text(path)
    rows = csv.reader(io.StringIO(text), delimiter=delimiter)
    return "\n".join(" | ".join(r) for r in rows if any(c.strip() for c in r))


def _json(path: str) -> str:
    raw = _read_text(path)
    try:
        return json.dumps(json.loads(raw), indent=1, ensure_ascii=False)
    except json.JSONDecodeError:
        return raw


class _HTMLText(HTMLParser):
    SKIP = {"script", "style", "noscript", "template", "svg"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "table"}

    def __init__(self):
        super().__init__()
        self.parts, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def _html_to_text(html: str) -> str:
    parser = _HTMLText()
    parser.feed(html)
    return "".join(parser.parts)


def _read_text(path: str) -> str:
    with open(path, "rb") as f:
        data = f.read()
    for enc in ("utf-8-sig", "utf-16"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _sniff_text(path: str, ext: str) -> str:
    """Accept an unknown file type only if it is clearly text."""
    with open(path, "rb") as f:
        head = f.read(8192)
    if b"\x00" in head:
        raise ExtractionError(f"{ext or 'This'} files aren't supported. Try {SUPPORTED_HINT}.")
    try:
        head.decode("utf-8")
    except UnicodeDecodeError as e:
        # A multi-byte char cut at the 8 KB boundary is fine; anything else is binary
        if e.start < len(head) - 4:
            raise ExtractionError(f"{ext or 'This'} files aren't supported. Try {SUPPORTED_HINT}.")
    return _read_text(path)
