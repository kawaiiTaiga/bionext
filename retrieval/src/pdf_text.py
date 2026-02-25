from __future__ import annotations

import re
from pathlib import Path

from pypdf import PdfReader


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def strip_header_footer(text: str) -> str:
    compact = normalize_whitespace(text)
    compact = re.sub(r"^.*?Page\s+\d+\s+sur\s+\d+\s+", "", compact, flags=re.IGNORECASE)
    compact = re.sub(
        r"Mode opératoir[e]?\s+PRELEVEM[\w\s.-]{0,180}MO_PREA_[\d_]+",
        "",
        compact,
        flags=re.IGNORECASE,
    )
    compact = re.sub(r"Date d’application\s*:\s*\d{2}/\d{2}/\d{4}", "", compact, flags=re.IGNORECASE)
    compact = re.sub(r"\bRédacteur\b[\s\S]{0,120}\bApprobateur\b[\s\S]{0,120}", "", compact, flags=re.IGNORECASE)
    return normalize_whitespace(compact)


def guess_section(page_text: str) -> str:
    m = re.search(r"\b(\d+(?:\.\d+)+)\.\s+([^.]{3,120})", page_text)
    if not m:
        return ""
    return f"{m.group(1)} {normalize_whitespace(m.group(2))}"


def extract_pdf_pages(file_path: Path) -> list[dict]:
    reader = PdfReader(str(file_path))
    pages: list[dict] = []
    for i, page in enumerate(reader.pages, start=1):
        raw = page.extract_text() or ""
        clean = strip_header_footer(raw)
        pages.append({"page": i, "text": clean, "section_hint": guess_section(clean)})
    return pages
