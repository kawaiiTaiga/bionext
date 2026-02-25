from __future__ import annotations

import multiprocessing as mp
import os
import re
import subprocess
from typing import Iterable

import numpy as np
from sentence_transformers import SentenceTransformer

from .chunker import canonicalize

E5_PREFIX = {
    "query": "query: ",
    "passage": "passage: ",
}

_MODEL_CACHE: dict[str, SentenceTransformer] = {}


def tokenize(text: str) -> list[str]:
    normalized = canonicalize(text)
    cleaned = re.sub(r"[^a-z0-9\s]", " ", normalized)
    return [t for t in cleaned.split() if len(t) > 1]


def _prep_texts(texts: Iterable[str], input_type: str) -> list[str]:
    prefix = E5_PREFIX.get(input_type, E5_PREFIX["passage"])
    return [f"{prefix}{t}" for t in texts]


def _load_model(model_name: str, device: str) -> SentenceTransformer:
    key = f"{model_name}::{device}"
    if key not in _MODEL_CACHE:
        _MODEL_CACHE[key] = SentenceTransformer(model_name, device=device)
    return _MODEL_CACHE[key]


def _parse_gpu_ids(raw: str) -> list[int]:
    return [int(x.strip()) for x in raw.split(",") if x.strip()]


def _detect_free_gpus(max_used_mb: int) -> list[int]:
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=index,memory.used",
                "--format=csv,noheader,nounits",
            ],
            text=True,
        )
    except Exception:  # noqa: BLE001
        return []

    ids: list[int] = []
    for line in out.strip().splitlines():
        idx_s, used_s = [x.strip() for x in line.split(",")]
        if int(used_s) <= max_used_mb:
            ids.append(int(idx_s))
    return ids


def resolve_devices() -> list[str]:
    gpu_ids_raw = os.getenv("EMBEDDING_GPU_IDS", "auto").strip().lower()
    max_used_mb = int(os.getenv("EMBEDDING_GPU_MAX_USED_MB", "4096"))

    if gpu_ids_raw in {"", "cpu", "none"}:
        return ["cpu"]
    if gpu_ids_raw == "auto":
        ids = _detect_free_gpus(max_used_mb)
        if not ids:
            return ["cpu"]
        return [f"cuda:{i}" for i in ids]

    ids = _parse_gpu_ids(gpu_ids_raw)
    if not ids:
        return ["cpu"]
    return [f"cuda:{i}" for i in ids]


def _worker_encode(args: tuple[str, str, list[tuple[int, str]], int]) -> list[tuple[int, list[float]]]:
    model_name, device, indexed_texts, batch_size = args
    model = SentenceTransformer(model_name, device=device)
    texts = [x[1] for x in indexed_texts]
    vectors = model.encode(
        texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    return [(idx, vec.tolist()) for (idx, _), vec in zip(indexed_texts, vectors, strict=True)]


def embed_texts(
    texts: list[str],
    *,
    input_type: str,
    model_name: str | None = None,
    batch_size: int | None = None,
    devices: list[str] | None = None,
) -> list[list[float]]:
    model_name = model_name or os.getenv("EMBEDDING_MODEL_NAME", "intfloat/multilingual-e5-large")
    batch_size = batch_size or int(os.getenv("EMBEDDING_BATCH_SIZE", "48"))
    devices = devices or resolve_devices()
    prepared = _prep_texts(texts, input_type=input_type)

    if len(devices) <= 1 or len(prepared) < 64:
        model = _load_model(model_name, devices[0])
        vectors = model.encode(
            prepared,
            batch_size=batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=True,
        )
        return np.asarray(vectors).tolist()

    indexed = list(enumerate(prepared))
    shards: list[list[tuple[int, str]]] = [[] for _ in devices]
    for i, item in enumerate(indexed):
        shards[i % len(devices)].append(item)

    tasks = [
        (model_name, device, shard, batch_size)
        for device, shard in zip(devices, shards, strict=True)
        if shard
    ]
    with mp.get_context("spawn").Pool(processes=len(tasks)) as pool:
        merged: list[tuple[int, list[float]]] = []
        for part in pool.map(_worker_encode, tasks):
            merged.extend(part)

    merged.sort(key=lambda x: x[0])
    return [vec for _, vec in merged]


def embed(text: str, *, input_type: str = "passage") -> list[float]:
    return embed_texts([text], input_type=input_type)[0]
