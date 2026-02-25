from __future__ import annotations

import math
import os
from typing import Any

from pymilvus import Collection, connections
from sentence_transformers import SentenceTransformer

def embed_query(model: SentenceTransformer, text: str) -> list[float]:
    vec = model.encode(
        [f"query: {text}"],
        batch_size=1,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )[0]
    return vec.tolist()


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text.split()) * 1.3)


class RetrievalClient:
    def __init__(self, address: str, collection_name: str) -> None:
        host, port = address.split(":", 1)
        connections.connect(alias="default", host=host, port=port)
        self.collection = Collection(collection_name)
        self.collection.load()
        model_name = os.getenv("EMBEDDING_MODEL_NAME", "intfloat/multilingual-e5-large")
        device = os.getenv("ORCH_EMBEDDING_DEVICE", "cpu")
        self.embed_model = SentenceTransformer(model_name, device=device)

    def search(self, query: str, top_k: int, context_budget_tokens: int) -> dict[str, Any]:
        vector = embed_query(self.embed_model, query)
        res = self.collection.search(
            data=[vector],
            anns_field="vector",
            param={"metric_type": "COSINE", "params": {"nprobe": 16}},
            limit=max(top_k, 1),
            output_fields=["text", "source_file", "page", "section"],
        )

        selected: list[dict[str, Any]] = []
        used = 0
        for hit in res[0]:
            text = hit.entity.get("text", "")
            t = estimate_tokens(text)
            if used + t > context_budget_tokens:
                break
            used += t
            selected.append(
                {
                    "score": float(hit.score),
                    "source_file": hit.entity.get("source_file"),
                    "page": hit.entity.get("page"),
                    "section": hit.entity.get("section"),
                    "text": text,
                }
            )

        return {"used_tokens": used, "results": selected}
