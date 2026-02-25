#!/usr/bin/env bash
# wait-for-vllm.sh
# 다른 컴포넌트(Orchestrator 등)가 시작 전에 vLLM이 준비될 때까지 대기
# 사용법: ./scripts/wait-for-vllm.sh [host] [port] [timeout_seconds]

set -euo pipefail

HOST="${1:-vllm}"
PORT="${2:-8000}"
TIMEOUT="${3:-300}"

echo "⏳ Waiting for vLLM at ${HOST}:${PORT} (timeout: ${TIMEOUT}s)..."

elapsed=0
while [ $elapsed -lt $TIMEOUT ]; do
  if curl -sf "http://${HOST}:${PORT}/health" > /dev/null 2>&1; then
    echo "✅ vLLM is ready! (took ${elapsed}s)"
    # 모델 정보 출력
    curl -s "http://${HOST}:${PORT}/v1/models" | python3 -m json.tool 2>/dev/null || true
    exit 0
  fi
  sleep 2
  elapsed=$((elapsed + 2))
done

echo "❌ vLLM did not become ready within ${TIMEOUT}s"
exit 1
