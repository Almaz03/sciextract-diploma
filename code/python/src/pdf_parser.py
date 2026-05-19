"""Module 1: PDF parsing and section extraction.

Two-pass approach:
  1. Font-based detection (PyMuPDF dict mode) — identifies headings by font
     size/weight, then classifies them via pattern matching.
  2. Text-based fallback (plain text mode) — pattern matching on raw lines.
"""

import re
from collections import Counter
from dataclasses import dataclass

import fitz  # PyMuPDF


class PDFParseError(Exception):
    pass


@dataclass
class Section:
    name: str
    text: str
    page_start: int
    page_end: int


@dataclass
class ParsedDocument:
    title: str
    authors: list[str]
    full_text: str
    sections: list[Section]
    num_pages: int
    filename: str


# --- Section heading patterns ---

# Optional numbering prefix: 1. / 2 / III. / A. / §3. / etc.
_NUM = r"(?:(?:\d+|[IVXLC]+|[A-Z])\.?\s+|§\s*\d+\.?\s+)?"

SECTION_PATTERNS = [
    # English
    (rf"(?i)^{_NUM}abstract\b", "abstract"),
    (rf"(?i)^{_NUM}introduction\b", "introduction"),
    (rf"(?i)^{_NUM}(?:related|prior)\s+works?\b", "related work"),
    (rf"(?i)^{_NUM}(?:background|preliminaries|overview)\b", "background"),
    (rf"(?i)^{_NUM}(?:(?:proposed\s+)?method(?:ology|s)?|(?:our\s+)?approach|framework)\b", "methods"),
    (rf"(?i)^{_NUM}(?:experimental?\s+)?(?:setup|results?|evaluation|experiments?|analysis)\b", "results"),
    (rf"(?i)^{_NUM}discussion\b", "discussion"),
    (rf"(?i)^{_NUM}(?:conclusions?|concluding\s+remarks?|summary(?:\s+and\s+(?:future\s+work|outlook))?|final\s+remarks?)\b", "conclusion"),
    (rf"(?i)^{_NUM}(?:references|bibliography)\b", "references"),
    (rf"(?i)^{_NUM}(?:appendix|appendices)\b", "appendix"),
    (rf"(?i)^{_NUM}acknowledge?ments?\b", "acknowledgments"),
    (rf"(?i)^{_NUM}(?:problem\s+(?:statement|formulation|definition)|motivation)\b", "introduction"),
    (rf"(?i)^{_NUM}future\s+work\b", "conclusion"),
    # Russian
    (rf"(?i)^{_NUM}аннотация\b", "abstract"),
    (rf"(?i)^{_NUM}введение\b", "introduction"),
    (rf"(?i)^{_NUM}обзор\s+литературы\b", "related work"),
    (rf"(?i)^{_NUM}метод(?:ы|ика|ология)?\b", "methods"),
    (rf"(?i)^{_NUM}результат(?:ы)?\b", "results"),
    (rf"(?i)^{_NUM}обсуждение\b", "discussion"),
    (rf"(?i)^{_NUM}заключение\b", "conclusion"),
    (rf"(?i)^{_NUM}список\s+(?:использованных\s+)?(?:источников|литературы)\b", "references"),
    (rf"(?i)^{_NUM}приложение\b", "appendix"),
    (rf"(?i)^{_NUM}(?:постановка\s+задачи|формулировка\s+проблемы)\b", "introduction"),
]

# Sections excluded from extraction output
_EXCLUDED_SECTIONS = frozenset({
    "references", "bibliography", "appendix", "acknowledgments",
})

# Numbered heading pattern (catches "3. Topological Properties" etc.)
_NUMBERED_RE = re.compile(r"^(?:\d+|[IVXLC]+|[A-Z])\.?\s+\S", re.IGNORECASE)


# --- Helpers ---

def _detect_section(line: str) -> str | None:
    """Detect if a line is a known section heading by text pattern."""
    stripped = line.strip()
    if not stripped or len(stripped) > 120:
        return None
    for pattern, section_name in SECTION_PATTERNS:
        if re.match(pattern, stripped):
            return section_name
    return None


def _clean_text(text: str) -> str:
    """Clean extracted text: fix hyphenation, normalize whitespace."""
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def _extract_metadata(doc: fitz.Document) -> tuple[str, list[str]]:
    """Extract title and authors from PDF metadata or first page."""
    meta = doc.metadata or {}
    title = meta.get("title", "").strip()
    author = meta.get("author", "").strip()

    if not title and doc.page_count > 0:
        first_page_text = doc[0].get_text("text")
        lines = [l.strip() for l in first_page_text.split("\n") if l.strip()]
        if lines:
            title = lines[0]

    authors = [a.strip() for a in author.split(",") if a.strip()] if author else []
    return title, authors


# --- Font-based heading detection ---

@dataclass
class _FontLine:
    """A line of text with font metadata."""
    text: str
    font_size: float
    is_bold: bool
    page_num: int


def _extract_font_lines(doc: fitz.Document) -> list[_FontLine]:
    """Extract text lines with font size/bold info via PyMuPDF dict mode."""
    result: list[_FontLine] = []
    try:
        for page_num in range(doc.page_count):
            page = doc[page_num]
            page_dict = page.get_text("dict")
            for block in page_dict.get("blocks", []):
                if block.get("type", 0) != 0:
                    continue
                for line_data in block.get("lines", []):
                    spans = line_data.get("spans", [])
                    if not spans:
                        continue
                    text = "".join(s["text"] for s in spans).strip()
                    if not text:
                        continue
                    total_chars = sum(len(s["text"]) for s in spans)
                    if total_chars == 0:
                        continue
                    avg_size = sum(
                        s["size"] * len(s["text"]) for s in spans
                    ) / total_chars
                    # Bold flag is bit 4 (value 16)
                    bold_chars = sum(
                        len(s["text"]) for s in spans
                        if s.get("flags", 0) & 16
                    )
                    is_bold = bold_chars > total_chars * 0.5
                    result.append(_FontLine(
                        text=text, font_size=avg_size,
                        is_bold=is_bold, page_num=page_num,
                    ))
    except Exception:
        # If dict mode fails, return empty — caller will use text fallback
        return []
    return result


def _find_body_font_size(lines: list[_FontLine]) -> float:
    """Find the most common font size (= body text), weighted by char count."""
    size_weight: Counter[float] = Counter()
    for line in lines:
        rounded = round(line.font_size * 2) / 2  # round to 0.5pt
        size_weight[rounded] += len(line.text)
    return size_weight.most_common(1)[0][0] if size_weight else 10.0


def _is_heading_by_font(line: _FontLine, body_size: float) -> bool:
    """Check if a line looks like a heading based on font properties."""
    text = line.text.strip()
    if len(text) > 120 or len(text) < 2:
        return False
    # Noticeably larger font (≥ 15% bigger)
    if line.font_size >= body_size * 1.15:
        return True
    # Bold at body size or larger
    if line.is_bold and line.font_size >= body_size * 0.95:
        return True
    # ALL CAPS (Latin or Cyrillic letters)
    alpha = re.sub(r"[^a-zA-Zа-яА-ЯёЁ]", "", text)
    if alpha and alpha == alpha.upper() and len(alpha) > 3 and len(text) < 80:
        return True
    return False


def _build_sections_from_font(
    lines: list[_FontLine], body_size: float,
) -> tuple[str, list[Section]]:
    """Build section list using font-based heading detection + patterns.

    Returns (full_text, sections).
    """
    headings: list[tuple[int, str]] = []  # (line_index, canonical_name)

    for i, line in enumerate(lines):
        text = line.text.strip()

        # Always try pattern match first (works even without font distinction)
        section_name = _detect_section(text)
        if section_name:
            headings.append((i, section_name))
            continue

        # Font-based candidate → try to classify
        if _is_heading_by_font(line, body_size):
            section_name = _detect_section(text)
            if section_name:
                headings.append((i, section_name))
            elif _NUMBERED_RE.match(text):
                # Unknown numbered heading — use cleaned text as name
                clean = re.sub(
                    r"^(?:\d+|[IVXLC]+|[A-Z])\.?\s+", "", text,
                ).strip().lower()
                if clean:
                    headings.append((i, clean))

    full_text = _clean_text("\n".join(l.text for l in lines))

    if not headings:
        return full_text, []

    sections: list[Section] = []
    for idx, (line_idx, name) in enumerate(headings):
        end_idx = (
            headings[idx + 1][0]
            if idx + 1 < len(headings)
            else len(lines)
        )
        section_text = _clean_text(
            "\n".join(l.text for l in lines[line_idx + 1 : end_idx])
        )
        if section_text and name not in _EXCLUDED_SECTIONS:
            sections.append(Section(
                name=name,
                text=section_text,
                page_start=lines[line_idx].page_num,
                page_end=lines[min(end_idx - 1, len(lines) - 1)].page_num,
            ))

    return full_text, sections


# --- Text-based fallback ---

def _split_into_sections_by_text(
    full_text: str, pages_text: list[tuple[int, str]] | None = None,
) -> list[Section]:
    """Fallback: split by text-only pattern matching on raw lines."""
    lines = full_text.split("\n")
    section_breaks: list[tuple[int, str]] = []

    for i, line in enumerate(lines):
        section_name = _detect_section(line)
        if section_name:
            section_breaks.append((i, section_name))

    if not section_breaks:
        return [Section(name="full_text", text=full_text, page_start=0, page_end=0)]

    sections: list[Section] = []
    for idx, (line_num, name) in enumerate(section_breaks):
        end_line = (
            section_breaks[idx + 1][0]
            if idx + 1 < len(section_breaks)
            else len(lines)
        )
        section_text = "\n".join(lines[line_num + 1 : end_line]).strip()

        if section_text and name not in _EXCLUDED_SECTIONS:
            sections.append(Section(
                name=name, text=section_text, page_start=0, page_end=0,
            ))

    return sections


# --- Main entry point ---

def parse_pdf(filepath: str) -> ParsedDocument:
    """Parse a PDF file and extract text with sections.

    Strategy:
      1. Try font-based section detection (reliable for well-formatted PDFs).
      2. Fall back to text-based pattern matching if font detection fails.

    Args:
        filepath: Path to the PDF file.

    Returns:
        ParsedDocument with extracted text and sections.

    Raises:
        PDFParseError: If the file cannot be parsed.
    """
    try:
        doc = fitz.open(filepath)
    except Exception as e:
        raise PDFParseError(f"Cannot open PDF: {filepath}: {e}") from e

    if doc.page_count == 0:
        doc.close()
        raise PDFParseError(f"PDF has no pages: {filepath}")

    num_pages = doc.page_count
    title, authors = _extract_metadata(doc)

    # --- Pass 1: font-based ---
    font_lines = _extract_font_lines(doc)
    full_text = ""
    sections: list[Section] = []

    if font_lines:
        body_size = _find_body_font_size(font_lines)
        full_text, sections = _build_sections_from_font(font_lines, body_size)

    # --- Pass 2: text-based fallback ---
    if not sections:
        pages_text = []
        for page_num in range(num_pages):
            page = doc[page_num]
            pages_text.append((page_num, page.get_text("text")))

        fallback_text = _clean_text("\n".join(t for _, t in pages_text))
        if fallback_text.strip():
            if not full_text.strip():
                full_text = fallback_text
            sections = _split_into_sections_by_text(fallback_text, pages_text)

    doc.close()

    if not full_text.strip():
        raise PDFParseError(
            f"No text extracted from PDF (possibly scanned): {filepath}"
        )

    if not sections:
        sections = [Section(
            name="full_text", text=full_text,
            page_start=0, page_end=num_pages - 1,
        )]

    return ParsedDocument(
        title=title,
        authors=authors,
        full_text=full_text,
        sections=sections,
        num_pages=num_pages,
        filename=filepath,
    )
