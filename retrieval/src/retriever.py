from __future__ import annotations

from . import config
from .chunker import canonicalize, estimate_tokens, infer_intent_tags
from .embedder import embed, tokenize
from .milvus_client import connect, ensure_collection, search_rows

QUERY_EXPANSIONS = {
    "hgpo": ["hyperglycemie provoquee voie orale", "oms", "who", "75g", "t60 t120"],
    "o'sullivan": ["o sullivan", "test 50g", "t60", "diabete gestationnel"],
    "fructose": ["test respiratoire fructose", "240 ml eau chaude", "intolerances"],
    "sibo": ["test sibo", "lactulose", "2h30", "non realisable enfant"],
    "vomit": ["vomissements precoces", "code vomi", "moins de 30 min", "plus de 30 min"],
    "perim": ["echec perim vomi", "tube non preleve", "nc sqlab", "biologiste garde"],
    "hp": ["helicobacter pylori", "test respiratoire uree", "heli-kit", "t30"],
    "scab": ["prelevement gale sarcoptes scabiei", "protocole"],
}


def expand_query(query: str, tags: list[str]) -> str:
    extra: list[str] = []
    for tag in tags:
        extra.extend(QUERY_EXPANSIONS.get(tag, []))
    return f"{query} {' '.join(extra)}".strip()


def lexical_score(query: str, candidate_text: str) -> float:
    q = set(tokenize(query))
    c = set(tokenize(candidate_text))
    if not q or not c:
        return 0.0
    overlap = sum(1 for token in q if token in c)
    return overlap / max(len(q), 1)


def section_bonus(query: str, payload: dict) -> float:
    q = canonicalize(query)
    bonus = 0.0
    section = (payload.get("section") or "").lower()
    tags = payload.get("intent_tags", [])

    if section and "protocol" in q and "test" in section:
        bonus += 0.03
    if "vomit" in q and "vomit" in tags:
        bonus += 0.06
    if "perim" in q and "perim" in tags:
        bonus += 0.06
    return bonus


def cut_by_budget(items: list[dict], budget_tokens: int) -> tuple[list[dict], int]:
    selected: list[dict] = []
    used = 0
    for item in items:
        t = estimate_tokens(item["payload"]["text"])
        if used + t > budget_tokens:
            break
        selected.append(item)
        used += t
    return selected, used


def search(query: str, top_k: int | None = None, context_budget_tokens: int | None = None) -> dict:
    top_k = top_k or config.DEFAULT_TOP_K
    context_budget_tokens = context_budget_tokens or config.DEFAULT_CONTEXT_BUDGET_TOKENS

    connect(config.MILVUS_ADDRESS)
    collection = ensure_collection(config.MILVUS_COLLECTION, config.VECTOR_SIZE)

    tags = infer_intent_tags(query)
    expanded = expand_query(query, tags)
    vector = embed(expanded, input_type="query")

    hits = search_rows(collection, vector, max(top_k * 4, 12))

    reranked = []
    for h in hits:
        sem = float(h.get("score", 0.0))
        lex = lexical_score(expanded, h["payload"]["text"])
        bonus = section_bonus(expanded, h["payload"])
        h["score_final"] = sem * 0.72 + lex * 0.28 + bonus
        reranked.append(h)

    reranked.sort(key=lambda x: x["score_final"], reverse=True)
    reranked = reranked[: max(top_k, 1)]

    selected, used_tokens = cut_by_budget(reranked, context_budget_tokens)
    return {
        "query": query,
        "expanded_query": expanded,
        "intent_tags": tags,
        "top_k": top_k,
        "context_budget_tokens": context_budget_tokens,
        "used_tokens": used_tokens,
        "results": [
            {
                "id": x["id"],
                "score": x["score_final"],
                "source_file": x["payload"]["source_file"],
                "page": x["payload"]["page"],
                "section": x["payload"]["section"],
                "token_estimate": x["payload"]["token_estimate"],
                "text": x["payload"]["text"],
                "intent_tags": x["payload"]["intent_tags"],
            }
            for x in selected
        ],
    }
