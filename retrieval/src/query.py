from __future__ import annotations

import argparse
import json

from .retriever import search


def main() -> None:
    parser = argparse.ArgumentParser(description="Run retrieval query")
    parser.add_argument("question", type=str)
    parser.add_argument("--top-k", type=int, default=None)
    parser.add_argument("--context-budget-tokens", type=int, default=None)
    args = parser.parse_args()

    result = search(args.question, top_k=args.top_k, context_budget_tokens=args.context_budget_tokens)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
