import json
import os
import random
from itertools import cycle

from locust import HttpUser, between, task


with open("questions.json", "r", encoding="utf-8") as f:
    QUESTIONS = json.load(f)


class RagUser(HttpUser):
    wait_time = between(
        float(os.getenv("THINK_TIME_MIN", "1")),
        float(os.getenv("THINK_TIME_MAX", "3")),
    )

    def on_start(self):
        qs = QUESTIONS[:]
        random.shuffle(qs)
        self.q_iter = cycle(qs)

    @task
    def chat(self):
        question = next(self.q_iter)
        body = {
            "model": os.getenv("MODEL_NAME", "local-llm"),
            "stream": False,
            "max_tokens": int(os.getenv("MAX_TOKENS", "256")),
            "messages": [{"role": "user", "content": question}],
            "rag": {
                "mode": os.getenv("RAG_MODE", "vector"),
                "top_k": int(os.getenv("TOP_K", "5")),
                "context_budget_tokens": int(os.getenv("CONTEXT_BUDGET_TOKENS", "3200")),
            },
        }
        self.client.post("/v1/chat/completions", json=body, name="chat_completions")
