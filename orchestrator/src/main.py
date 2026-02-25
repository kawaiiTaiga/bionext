from __future__ import annotations

import os
import time
import uuid
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from starlette.responses import StreamingResponse

from .retrieval_client import RetrievalClient

app = FastAPI(title="bionext-orchestrator")

VLLM_BASE_URL = os.getenv("VLLM_BASE_URL", "http://vllm:8000")
MILVUS_ADDRESS = os.getenv("MILVUS_ADDRESS", "milvus:19530")
MILVUS_COLLECTION = os.getenv("MILVUS_COLLECTION", "bionext_prelevements")
MAX_TOKENS_DEFAULT = int(os.getenv("MAX_TOKENS_DEFAULT", "256"))
TOP_K_DEFAULT = int(os.getenv("TOP_K_DEFAULT", "5"))
CONTEXT_BUDGET_DEFAULT = int(os.getenv("CONTEXT_BUDGET_TOKENS_DEFAULT", "3200"))
RETRIEVAL_TIMEOUT_MS = int(os.getenv("RETRIEVAL_TIMEOUT_MS", "1500"))
LLM_TIMEOUT_MS = int(os.getenv("LLM_TIMEOUT_MS", "45000"))

retrieval_client: RetrievalClient | None = None


class RagOptions(BaseModel):
    mode: str = "vector"
    top_k: int = TOP_K_DEFAULT
    context_budget_tokens: int = CONTEXT_BUDGET_DEFAULT


class ChatRequest(BaseModel):
    model: str | None = None
    messages: list[dict[str, Any]]
    max_tokens: int = Field(default=MAX_TOKENS_DEFAULT)
    stream: bool = False
    rag: RagOptions = Field(default_factory=RagOptions)


@app.on_event("startup")
async def startup_event() -> None:
    global retrieval_client
    retrieval_client = RetrievalClient(MILVUS_ADDRESS, MILVUS_COLLECTION)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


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
        t0 = time.time()
        try:
            result = retrieval_client.search(
                query=user_message.get("content", ""),
                top_k=req.rag.top_k,
                context_budget_tokens=req.rag.context_budget_tokens,
            )
            context_text = "\n\n".join(r["text"] for r in result["results"])
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=503, detail=f"retrieval failed: {exc}") from exc
        if (time.time() - t0) * 1000 > RETRIEVAL_TIMEOUT_MS:
            raise HTTPException(status_code=504, detail="retrieval timeout")

    system_prompt = (
        "You are a lab protocol assistant. Use only provided context. "
        "If uncertain, say you are unsure.\n\n"
        f"[CONTEXT]\n{context_text}\n[/CONTEXT]"
    )

    outbound = {
        "model": req.model,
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
