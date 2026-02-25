from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import config
from .chunker import chunk_pages, estimate_tokens
from .embedder import embed_texts
from .milvus_client import FIELDS, connect, ensure_collection, insert_rows
from .pdf_text import extract_pdf_pages


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_chunk_row(chunk: dict, source_file: str, vector: list[float]) -> dict:
    return {
        FIELDS["id"]: str(uuid.uuid4()),
        FIELDS["vector"]: vector,
        FIELDS["text"]: chunk["text"],
        FIELDS["source_file"]: source_file,
        FIELDS["page"]: int(chunk["page"]),
        FIELDS["section"]: chunk.get("section", ""),
        FIELDS["ingested_at"]: now_iso(),
        FIELDS["intent_tags"]: ",".join(chunk.get("intent_tags", [])),
        FIELDS["token_estimate"]: estimate_tokens(chunk["text"]),
    }


def summarize_lengths(chunks: list[dict]) -> dict:
    lens = [len(c["text"]) for c in chunks]
    total = sum(lens)
    return {
        "total_chunks": len(lens),
        "avg_chunk_chars": round(total / len(lens)) if lens else 0,
        "max_chunk_chars": max(lens) if lens else 0,
    }


def index_file(collection, file_path: Path, started_at: float, dry_run: bool) -> dict:
    pages = extract_pdf_pages(file_path)
    chunks = chunk_pages(
        pages,
        {
            "target_chars": config.INDEX_TARGET_CHARS,
            "max_chars": config.INDEX_MAX_CHARS,
            "overlap_chars": config.INDEX_OVERLAP_CHARS,
        },
    )

    if not dry_run:
        vectors = embed_texts(
            [chunk["text"] for chunk in chunks],
            input_type="passage",
        )
        rows = [build_chunk_row(chunk, file_path.name, vector) for chunk, vector in zip(chunks, vectors, strict=True)]
        batch_size = 128
        for i in range(0, len(rows), batch_size):
            insert_rows(collection, rows[i : i + batch_size])

    summary = summarize_lengths(chunks)
    summary["source_file"] = file_path.name
    summary["pages"] = len(pages)
    summary["indexing_seconds"] = f"{(time.time() - started_at):.2f}"
    return summary


def run() -> None:
    t0 = time.time()
    dry_run = os.getenv("DRY_RUN", "0") == "1"

    collection = None
    if not dry_run:
        connect(config.MILVUS_ADDRESS)
        collection = ensure_collection(config.MILVUS_COLLECTION, config.VECTOR_SIZE)

    files = config.list_pdf_files(config.PDF_DIR)
    if not files:
        raise RuntimeError(f"No PDF found in {config.PDF_DIR}")

    rows = [index_file(collection, file_path, t0, dry_run) for file_path in files]
    report = {
        "indexed_at": now_iso(),
        "dry_run": dry_run,
        "milvus_address": config.MILVUS_ADDRESS,
        "collection": config.MILVUS_COLLECTION,
        "files": rows,
        "total_chunks": sum(r["total_chunks"] for r in rows),
        "total_indexing_seconds": f"{(time.time() - t0):.2f}",
    }

    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = config.RESULTS_DIR / "indexing_report.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if dry_run:
        print(f"DRY_RUN complete. Built {report['total_chunks']} chunks (no Milvus write).")
    else:
        print(f"Indexed {report['total_chunks']} chunks into '{config.MILVUS_COLLECTION}'.")
    print(f"Report written: {out_path}")


if __name__ == "__main__":
    run()
