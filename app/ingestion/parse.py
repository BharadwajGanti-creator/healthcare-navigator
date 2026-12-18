"""HTML/PDF text extraction with explicit parse issues."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

from bs4 import BeautifulSoup
from pypdf import PdfReader
from pypdf.errors import PdfReadError, PyPdfError

from app.contracts.ingestion_artifacts import ParseIssue, ParseIssueSeverity
from app.ingestion import PARSER_VERSION

_EURO_TOKEN = re.compile(r"€|\bEUR\b", re.IGNORECASE)


@dataclass
class ParsedSection:
    heading_path: list[str]
    text: str
    byte_offset_start: int | None = None
    byte_offset_end: int | None = None
    page_number: int | None = None


@dataclass
class ParsedDocument:
    sections: list[ParsedSection]
    plain_text: str
    issues: list[ParseIssue]


def _normalize_whitespace(text: str) -> str:
    lines = [line.strip() for line in text.splitlines()]
    lines = [line for line in lines if line]
    return "\n".join(lines)


def parse_html(source_id: str, body: bytes) -> ParsedDocument:
    issues: list[ParseIssue] = []
    try:
        html = body.decode("utf-8")
    except UnicodeDecodeError:
        html = body.decode("utf-8", errors="replace")
        issues.append(
            ParseIssue(
                source_id=source_id,
                severity=ParseIssueSeverity.WARNING,
                message="HTML decoded with replacement characters",
            )
        )

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    sections: list[ParsedSection] = []
    heading_path: list[str] = []
    cursor = 0

    for element in soup.find_all(["h1", "h2", "h3", "h4", "p", "li"]):
        text = _normalize_whitespace(element.get_text(separator=" "))
        if not text:
            continue
        name = element.name or "block"
        if name.startswith("h"):
            level = int(name[1])
            heading_path = heading_path[: level - 1]
            heading_path.append(text)
        start = cursor
        end = start + len(text)
        sections.append(
            ParsedSection(
                heading_path=list(heading_path),
                text=text,
                byte_offset_start=start,
                byte_offset_end=end,
            )
        )
        cursor = end + 1

    plain = _normalize_whitespace(soup.get_text(separator="\n"))
    if not plain:
        issues.append(
            ParseIssue(
                source_id=source_id,
                severity=ParseIssueSeverity.ERROR,
                message="HTML produced no extractable text",
            )
        )

    return ParsedDocument(sections=sections, plain_text=plain, issues=issues)


def parse_pdf(source_id: str, body: bytes) -> ParsedDocument:
    issues: list[ParseIssue] = []
    sections: list[ParsedSection] = []
    try:
        reader = PdfReader(io.BytesIO(body), strict=False)
    except (PdfReadError, PyPdfError, Exception) as exc:
        issues.append(
            ParseIssue(
                source_id=source_id,
                severity=ParseIssueSeverity.ERROR,
                message="PDF parsing failed",
                detail={"error": str(exc), "parser_version": PARSER_VERSION},
            )
        )
        return ParsedDocument(sections=[], plain_text="", issues=issues)

    page_texts: list[str] = []
    for page_index, page in enumerate(reader.pages, start=1):
        try:
            extracted = page.extract_text() or ""
        except Exception as exc:
            issues.append(
                ParseIssue(
                    source_id=source_id,
                    severity=ParseIssueSeverity.WARNING,
                    message=f"PDF page {page_index} extraction failed",
                    detail={"error": str(exc)},
                )
            )
            extracted = ""
        normalized = _normalize_whitespace(extracted)
        page_texts.append(normalized)
        if normalized:
            sections.append(
                ParsedSection(
                    heading_path=[f"page_{page_index}"],
                    text=normalized,
                    page_number=page_index,
                )
            )

    plain = _normalize_whitespace("\n\n".join(page_texts))
    if not plain:
        issues.append(
            ParseIssue(
                source_id=source_id,
                severity=ParseIssueSeverity.WARNING,
                message="PDF produced no extractable text",
            )
        )

    return ParsedDocument(sections=sections, plain_text=plain, issues=issues)


def contains_currency_tokens(text: str) -> bool:
    return bool(_EURO_TOKEN.search(text))
