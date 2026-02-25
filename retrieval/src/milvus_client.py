from __future__ import annotations

from pymilvus import Collection, CollectionSchema, DataType, FieldSchema, connections, utility

FIELDS = {
    "id": "id",
    "vector": "vector",
    "text": "text",
    "source_file": "source_file",
    "page": "page",
    "section": "section",
    "ingested_at": "ingested_at",
    "intent_tags": "intent_tags",
    "token_estimate": "token_estimate",
}


def parse_host_port(address: str) -> tuple[str, str]:
    host, port = address.split(":", 1)
    return host, port


def connect(address: str, alias: str = "default") -> None:
    host, port = parse_host_port(address)
    connections.connect(alias=alias, host=host, port=port)


def _extract_vector_dim(collection: Collection) -> int | None:
    try:
        schema_dict = collection.schema.to_dict()
        for f in schema_dict.get("fields", []):
            if f.get("name") == FIELDS["vector"]:
                params = f.get("params", {}) or {}
                if "dim" in params:
                    return int(params["dim"])
                type_params = f.get("type_params", {}) or {}
                if "dim" in type_params:
                    return int(type_params["dim"])
    except Exception:  # noqa: BLE001
        pass

    vector_field = next((f for f in collection.schema.fields if f.name == FIELDS["vector"]), None)
    if vector_field is None:
        return None

    params = getattr(vector_field, "params", None) or {}
    if isinstance(params, dict) and "dim" in params:
        return int(params["dim"])
    type_params = getattr(vector_field, "type_params", None) or {}
    if isinstance(type_params, dict) and "dim" in type_params:
        return int(type_params["dim"])
    return None


def ensure_collection(collection_name: str, vector_size: int) -> Collection:
    if not utility.has_collection(collection_name):
        schema = CollectionSchema(
            fields=[
                FieldSchema(name=FIELDS["id"], dtype=DataType.VARCHAR, is_primary=True, max_length=64),
                FieldSchema(name=FIELDS["vector"], dtype=DataType.FLOAT_VECTOR, dim=vector_size),
                FieldSchema(name=FIELDS["text"], dtype=DataType.VARCHAR, max_length=65535),
                FieldSchema(name=FIELDS["source_file"], dtype=DataType.VARCHAR, max_length=256),
                FieldSchema(name=FIELDS["page"], dtype=DataType.INT64),
                FieldSchema(name=FIELDS["section"], dtype=DataType.VARCHAR, max_length=512),
                FieldSchema(name=FIELDS["ingested_at"], dtype=DataType.VARCHAR, max_length=64),
                FieldSchema(name=FIELDS["intent_tags"], dtype=DataType.VARCHAR, max_length=512),
                FieldSchema(name=FIELDS["token_estimate"], dtype=DataType.INT64),
            ],
            description="Bionext retrieval chunks",
        )
        collection = Collection(name=collection_name, schema=schema)
        collection.create_index(
            field_name=FIELDS["vector"],
            index_params={"index_type": "AUTOINDEX", "metric_type": "COSINE", "params": {}},
        )
    else:
        collection = Collection(name=collection_name)
        current_dim = _extract_vector_dim(collection)
        if current_dim not in (None, vector_size):
            raise RuntimeError(
                f"Collection '{collection_name}' dim={current_dim}, expected={vector_size}. "
                "Drop/recreate the collection before re-indexing.\n"
                "Example:\n"
                "python3 -c \"from pymilvus import connections, utility; "
                "connections.connect(host='milvus', port='19530'); "
                "utility.drop_collection('bionext_prelevements')\""
            )

    collection.load()
    return collection


def insert_rows(collection: Collection, rows: list[dict]) -> None:
    if not rows:
        return
    collection.insert(rows)
    collection.flush()


def search_rows(collection: Collection, vector: list[float], limit: int) -> list[dict]:
    results = collection.search(
        data=[vector],
        anns_field=FIELDS["vector"],
        param={"metric_type": "COSINE", "params": {"nprobe": 16}},
        limit=limit,
        output_fields=[
            FIELDS["text"],
            FIELDS["source_file"],
            FIELDS["page"],
            FIELDS["section"],
            FIELDS["ingested_at"],
            FIELDS["intent_tags"],
            FIELDS["token_estimate"],
        ],
    )

    hits = []
    for hit in results[0]:
        entity = hit.entity
        tags = (entity.get(FIELDS["intent_tags"]) or "").split(",")
        hits.append(
            {
                "id": str(hit.id),
                "score": float(hit.score),
                "payload": {
                    "text": entity.get(FIELDS["text"], ""),
                    "source_file": entity.get(FIELDS["source_file"], ""),
                    "page": int(entity.get(FIELDS["page"], 0)),
                    "section": entity.get(FIELDS["section"], ""),
                    "ingested_at": entity.get(FIELDS["ingested_at"], ""),
                    "intent_tags": [t.strip() for t in tags if t.strip()],
                    "token_estimate": int(entity.get(FIELDS["token_estimate"], 0)),
                },
            }
        )
    return hits
