from __future__ import annotations

import asyncio
import logging
import os
import uuid
from typing import Any, Literal

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.responses import StreamingResponse

from .retrieval_client import RetrievalClient

app = FastAPI(title="bionext-orchestrator")
logger = logging.getLogger(__name__)

VLLM_BASE_URL = os.getenv("VLLM_BASE_URL", "http://vllm:8000")
MILVUS_ADDRESS = os.getenv("MILVUS_ADDRESS", "milvus:19530")
MILVUS_COLLECTION = os.getenv("MILVUS_COLLECTION", "bionext_prelevements")
DEFAULT_MODEL_NAME = os.getenv("MODEL_NAME", "Qwen3-14B")
MAX_TOKENS_DEFAULT = int(os.getenv("MAX_TOKENS_DEFAULT", "256"))
TOP_K_DEFAULT = int(os.getenv("TOP_K_DEFAULT", "5"))
CONTEXT_BUDGET_DEFAULT = int(os.getenv("CONTEXT_BUDGET_TOKENS_DEFAULT", "3200"))
RETRIEVAL_TIMEOUT_MS = int(os.getenv("RETRIEVAL_TIMEOUT_MS", "1500"))
LLM_TIMEOUT_MS = int(os.getenv("LLM_TIMEOUT_MS", "45000"))
RAG_ENABLED = os.getenv("RAG_ENABLED", "1") == "1"
RETRIEVAL_STARTUP_STRICT = os.getenv("RETRIEVAL_STARTUP_STRICT", "0") == "1"

retrieval_client: RetrievalClient | None = None
retrieval_client_lock = asyncio.Lock()


class RagOptions(BaseModel):
    mode: Literal["vector", "off"] = "vector"
    top_k: int = TOP_K_DEFAULT
    context_budget_tokens: int = CONTEXT_BUDGET_DEFAULT


class ChatRequest(BaseModel):
    model: str | None = None
    messages: list[dict[str, Any]]
    max_tokens: int = Field(default=MAX_TOKENS_DEFAULT)
    stream: bool = False
    rag: RagOptions = Field(default_factory=RagOptions)


def _build_retrieval_client() -> RetrievalClient:
    return RetrievalClient(MILVUS_ADDRESS, MILVUS_COLLECTION)


async def _ensure_retrieval_client() -> RetrievalClient:
    global retrieval_client
    if retrieval_client is not None:
        return retrieval_client

    async with retrieval_client_lock:
        if retrieval_client is not None:
            return retrieval_client
        retrieval_client = await run_in_threadpool(_build_retrieval_client)
        return retrieval_client


@app.on_event("startup")
async def startup_event() -> None:
    if not RAG_ENABLED:
        logger.warning("RAG is disabled by RAG_ENABLED=0")
        return
    try:
        await _ensure_retrieval_client()
        logger.info("Retrieval client initialized")
    except Exception as exc:  # noqa: BLE001
        if RETRIEVAL_STARTUP_STRICT:
            raise
        logger.warning("Retrieval client init failed at startup; will retry lazily. error=%s", exc)


@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "rag_enabled": RAG_ENABLED,
        "retrieval_ready": retrieval_client is not None,
    }


@app.post("/v1/chat/completions")
async def chat_completions(req: ChatRequest) -> Any:
    request_id = str(uuid.uuid4())

    if not req.messages:
        raise HTTPException(status_code=400, detail="messages is required")

    user_message = next((m for m in reversed(req.messages) if m.get("role") == "user"), None)
    if not user_message:
        raise HTTPException(status_code=400, detail="user message not found")

    context_text = ""
    if req.rag.mode == "vector":
        if not RAG_ENABLED:
            raise HTTPException(status_code=503, detail="rag is disabled")
        try:
            client = await _ensure_retrieval_client()
            result = await asyncio.wait_for(
                run_in_threadpool(
                    client.search,
                    user_message.get("content", ""),
                    req.rag.top_k,
                    req.rag.context_budget_tokens,
                ),
                timeout=RETRIEVAL_TIMEOUT_MS / 1000,
            )
            context_text = "\n\n".join(r["text"] for r in result["results"])
        except asyncio.TimeoutError as exc:
            raise HTTPException(status_code=504, detail="retrieval timeout") from exc
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=503, detail=f"retrieval failed: {exc}") from exc

    system_prompt = (
        "You are a lab protocol assistant. Use only provided context. "
        "If uncertain, say you are unsure.\n\n"
        f"[CONTEXT]\n{context_text}\n[/CONTEXT]"
    )

    outbound = {
        "model": req.model or DEFAULT_MODEL_NAME,
        "messages": [{"role": "system", "content": system_prompt}] + req.messages,
        "max_tokens": req.max_tokens,
        "stream": req.stream,
    }

    if req.stream:
        async def event_stream() -> Any:
            try:
                async with httpx.AsyncClient(timeout=LLM_TIMEOUT_MS / 1000) as client:
                    async with client.stream(
                        "POST",
                        f"{VLLM_BASE_URL}/v1/chat/completions",
                        json=outbound,
                    ) as llm_res:
                        if llm_res.status_code >= 400:
                            detail = (await llm_res.aread()).decode(errors="ignore")
                            raise HTTPException(status_code=llm_res.status_code, detail=detail)
                        async for chunk in llm_res.aiter_bytes():
                            if chunk:
                                yield chunk
            except HTTPException:
                raise
            except Exception as exc:  # noqa: BLE001
                raise HTTPException(status_code=503, detail=f"llm stream failed: {exc}") from exc

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
        )

    try:
        async with httpx.AsyncClient(timeout=LLM_TIMEOUT_MS / 1000) as client:
            llm_res = await client.post(f"{VLLM_BASE_URL}/v1/chat/completions", json=outbound)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"llm call failed: {exc}") from exc

    if llm_res.status_code >= 400:
        raise HTTPException(status_code=llm_res.status_code, detail=llm_res.text)

    body = llm_res.json()
    body.setdefault("id", request_id)
    return body
