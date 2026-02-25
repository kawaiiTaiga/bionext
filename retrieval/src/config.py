from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
PDF_DIR = Path(os.getenv("PDF_DIR", str(ROOT_DIR)))
RESULTS_DIR = Path(os.getenv("RESULTS_DIR", str(ROOT_DIR / "results")))
MILVUS_ADDRESS = os.getenv("MILVUS_ADDRESS", "localhost:19530")
MILVUS_COLLECTION = os.getenv("MILVUS_COLLECTION", "bionext_prelevements")
VECTOR_SIZE = int(os.getenv("VECTOR_SIZE", "1024"))
INDEX_TARGET_CHARS = int(os.getenv("INDEX_TARGET_CHARS", "850"))
INDEX_MAX_CHARS = int(os.getenv("INDEX_MAX_CHARS", "980"))
INDEX_OVERLAP_CHARS = int(os.getenv("INDEX_OVERLAP_CHARS", "140"))
DEFAULT_TOP_K = int(os.getenv("TOP_K", "5"))
DEFAULT_CONTEXT_BUDGET_TOKENS = int(os.getenv("CONTEXT_BUDGET_TOKENS", "3200"))


def list_pdf_files(pdf_dir: Path) -> list[Path]:
    return sorted([p for p in pdf_dir.iterdir() if p.suffix.lower() == ".pdf"])
