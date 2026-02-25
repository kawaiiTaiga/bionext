#!/usr/bin/env bash
# smoke-test.sh
# vLLM 엔드포인트 기본 검증 (Done 기준 체크)
# 사용법: ./scripts/smoke-test.sh [base_url]

set -euo pipefail

BASE_URL="${1:-http://localhost:8000}"

RED='\033[0;31m'
GREEN='\033[0;32m'
NC='\033[0m'

pass=0
fail=0

check() {
  local name="$1"
  local result="$2"
  if [ "$result" -eq 0 ]; then
    echo -e "  ${GREEN}✅ PASS${NC}: $name"
    pass=$((pass + 1))
  else
    echo -e "  ${RED}❌ FAIL${NC}: $name"
    fail=$((fail + 1))
  fi
}

echo "=========================================="
echo " vLLM Smoke Test"
echo " Target: ${BASE_URL}"
echo "=========================================="
echo ""

# 1) Health endpoint
echo "[1/5] Health check..."
curl -sf "${BASE_URL}/health" > /dev/null 2>&1
check "GET /health returns 200" $?

# 2) Models endpoint
echo "[2/5] Models endpoint..."
models=$(curl -sf "${BASE_URL}/v1/models" 2>/dev/null)
echo "$models" | python3 -c "import sys,json; d=json.load(sys.stdin); assert len(d['data'])>0" 2>/dev/null
check "GET /v1/models returns model list" $?

# 3) Non-streaming completion
echo "[3/5] Non-streaming chat completion..."
response=$(curl -sf "${BASE_URL}/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "'"$(echo "$models" | python3 -c "import sys,json; print(json.load(sys.stdin)['data'][0]['id'])")"'",
    "messages": [{"role": "user", "content": "Say hello in one word."}],
    "max_tokens": 16,
    "stream": false
  }' 2>/dev/null)
echo "$response" | python3 -c "import sys,json; d=json.load(sys.stdin); assert d['choices'][0]['message']['content']" 2>/dev/null
check "POST /v1/chat/completions (non-streaming)" $?

# 4) Streaming completion
echo "[4/5] Streaming chat completion..."
model_id=$(echo "$models" | python3 -c "import sys,json; print(json.load(sys.stdin)['data'][0]['id'])")
stream_out=$(curl -sf "${BASE_URL}/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "'"${model_id}"'",
    "messages": [{"role": "user", "content": "Say hi."}],
    "max_tokens": 16,
    "stream": true
  }' 2>/dev/null)
echo "$stream_out" | grep -q "data:" 2>/dev/null
check "POST /v1/chat/completions (streaming SSE)" $?

# 5) Metrics endpoint
echo "[5/5] Prometheus metrics..."
curl -sf "${BASE_URL}/metrics" | grep -q "vllm" 2>/dev/null
check "GET /metrics returns Prometheus metrics" $?

echo ""
echo "=========================================="
echo " Results: ${pass} passed, ${fail} failed"
echo "=========================================="

[ "$fail" -eq 0 ] && exit 0 || exit 1
