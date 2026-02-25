from __future__ import annotations

import math
import re
import unicodedata

from .pdf_text import normalize_whitespace

SECTION_RE = re.compile(r"(?=\b\d+(?:\.\d+){1,3}\.\s+[A-ZÀ-ÿ])")
STEP_RE = re.compile(r"(?=\s(?:\d+\.|[-•]))")

QUERY_HINTS: dict[str, list[str]] = {
    "hgpo": ["hyperglycemie", "oral glucose", "who", "oms", "t0", "t60", "t120", "75g", "50g"],
    "o'sullivan": ["o sullivan", "gestationnel", "50g", "t60"],
    "fructose": ["breath test", "test respiratoire", "intolerances", "240 ml"],
    "sibo": ["lactulose", "test respiratoire", "2h30", "non realisable chez l'enfant"],
    "vomit": ["vomi", "vomissements", "moins de 30 min", "plus de 30 minutes", "code vomi"],
    "perim": ["echec", "tube non preleve", "nc", "sqlab", "geslab"],
    "hp": ["helicobacter pylori", "uree", "heli-kit", "t30"],
    "scab": ["gale", "sarcoptes scabiei", "prelevement"],
    "failed sample collection": ["echec complet", "incident", "reprélèvement", "nc"],
}


def canonicalize(text: str) -> str:
    s = unicodedata.normalize("NFD", text)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return s.lower()


def split_structural_blocks(page_text: str) -> list[str]:
    by_section = [normalize_whitespace(x) for x in SECTION_RE.split(page_text) if normalize_whitespace(x)]
    blocks: list[str] = []
    for section_text in by_section:
        if len(section_text) <= 420:
            blocks.append(section_text)
            continue
        by_steps = [normalize_whitespace(x) for x in STEP_RE.split(section_text) if normalize_whitespace(x)]
        blocks.extend(by_steps)
    return blocks


def sliding_windows(text: str, max_chars: int, overlap_chars: int, target_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]

    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + target_chars, len(text))
        soft = text[start : min(start + max_chars, len(text))]
        sentence_cut = max(soft.rfind(". "), soft.rfind("; "), soft.rfind(" : "))
        if sentence_cut > 140:
            end = start + sentence_cut + 1
        else:
            end = min(start + max_chars, len(text))

        piece = normalize_whitespace(text[start:end])
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap_chars, start + 1)
    return chunks


def infer_intent_tags(text: str) -> list[str]:
    norm = canonicalize(text)
    hits: list[str] = []
    for tag, hints in QUERY_HINTS.items():
        if any(canonicalize(h) in norm for h in hints) or tag in norm:
            hits.append(tag)
    return hits


def section_from_chunk(text: str, section_hint: str) -> str:
    m = re.match(r"^(\d+(?:\.\d+){1,3})\.\s+([^.]{3,120})", text)
    if not m:
        return section_hint or ""
    return f"{m.group(1)} {normalize_whitespace(m.group(2))}"


def chunk_page(page_obj: dict, opts: dict) -> list[dict]:
    blocks = split_structural_blocks(page_obj["text"])
    preliminary: list[dict] = []

    for block in blocks:
        pieces = sliding_windows(block, opts["max_chars"], opts["overlap_chars"], opts["target_chars"])
        for piece in pieces:
            if len(piece) < 80:
                continue
            preliminary.append(
                {
                    "text": piece,
                    "section": section_from_chunk(piece, page_obj.get("section_hint", "")),
                    "intent_tags": infer_intent_tags(piece),
                }
            )

    chunks: list[dict] = []
    buffer: dict | None = None
    min_chars = math.floor(opts["target_chars"] * 0.52)
    for part in preliminary:
        if buffer is None:
            buffer = dict(part)
            continue
        same_section = buffer["section"] == part["section"]
        next_len = len(buffer["text"]) + 1 + len(part["text"])
        if same_section and next_len <= opts["max_chars"] and len(buffer["text"]) < min_chars:
            buffer["text"] = f"{buffer['text']} {part['text']}"
            buffer["intent_tags"] = sorted(set(buffer["intent_tags"]) | set(part["intent_tags"]))
            continue
        chunks.append(buffer)
        buffer = dict(part)

    if buffer:
        chunks.append(buffer)
    return chunks


def chunk_pages(pages: list[dict], opts: dict) -> list[dict]:
    out: list[dict] = []
    for page_obj in pages:
        for c in chunk_page(page_obj, opts):
            out.append({**c, "page": page_obj["page"]})
    return out


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text.split()) * 1.3)
