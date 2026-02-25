from __future__ import annotations

from . import config
from .pdf_text import extract_pdf_pages


def main() -> None:
    files = config.list_pdf_files(config.PDF_DIR)
    for file_path in files:
        pages = extract_pdf_pages(file_path)
        print(f"\n=== {file_path.name} ({len(pages)} pages) ===")
        for p in pages:
            if not p["text"]:
                continue
            snippet = " ".join(p["text"].split())[:220]
            print(f"[p{p['page']}] {snippet}")


if __name__ == "__main__":
    main()
