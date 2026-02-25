# vLLM Component — E2E RAG Capacity Test

> **Qwen3-14B** (FP16, Tensor Parallel=4) on **RTX 5090 x4 (128GB VRAM)**  
> 목표: KV cache 극대화 → 최대 동시 사용자 수 확보

---

## 빠른 시작

### 1. 모델 다운로드

```bash
# HuggingFace에서 Qwen3-14B 다운로드
huggingface-cli download Qwen/Qwen3-14B \
  --local-dir ./models/Qwen/Qwen3-14B
```

### 2. 네트워크 생성 (독립 실행 시)

```bash
docker network create rag-network
```

### 3. 실행

```bash
docker compose up -d
```

### 4. 검증

```bash
# 모델 로딩 대기 (14B + TP=4, 약 1~3분)
./scripts/wait-for-vllm.sh localhost 8000 300

# 전체 스모크 테스트
./scripts/smoke-test.sh http://localhost:8000
```

---

## 하드웨어 / 리소스 배치

```
GPU 0 (RTX 5090 32GB) ─ vLLM TP rank 0  ─ 모델 ~7GB + KV cache ~23GB
GPU 1 (RTX 5090 32GB) ─ vLLM TP rank 1  ─ 모델 ~7GB + KV cache ~23GB
GPU 2 (RTX 5090 32GB) ─ vLLM TP rank 2  ─ 모델 ~7GB + KV cache ~23GB
GPU 3 (RTX 5090 32GB) ─ vLLM TP rank 3  ─ 모델 ~7GB + KV cache ~23GB
                                           ─────────────────────────
                                           총 KV cache: ~92GB
```

---

## API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| `POST` | `/v1/chat/completions` | OpenAI Chat Completions (스트리밍/비스트리밍) |
| `GET`  | `/health` | 헬스체크 |
| `GET`  | `/v1/models` | 로드된 모델 목록 |
| `GET`  | `/metrics` | Prometheus 메트릭 |

### 호출 예시

```bash
# 비스트리밍
curl http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Qwen3-14B",
    "messages": [{"role": "user", "content": "Hello!"}],
    "max_tokens": 256
  }'

# 스트리밍
curl http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Qwen3-14B",
    "messages": [{"role": "user", "content": "Hello!"}],
    "max_tokens": 256,
    "stream": true
  }'
```

---

## 설정 파라미터 레퍼런스

| 카테고리 | 변수 | 값 | 설명 |
|----------|------|----|------|
| **모델** | `MODEL_PATH` | `/models/Qwen/Qwen3-14B` | 컨테이너 내 경로 |
| | `MODEL_NAME` | `Qwen3-14B` | served model name |
| | `HOST_MODEL_DIR` | `./models` | 호스트 모델 디렉토리 |
| **컨텍스트** | `MAX_MODEL_LEN` | `8192` | prompt + completion 상한 |
| **성능** | `GPU_MEMORY_UTILIZATION` | `0.95` | KV cache 극대화 |
| | `MAX_NUM_BATCHED_TOKENS` | `8192` | 배치 토큰 상한 |
| | `MAX_NUM_SEQS` | `256` | 동시 시퀀스 상한 |
| **병렬화** | `TENSOR_PARALLEL_SIZE` | `4` | 4x RTX 5090 |
| **정밀도** | `DTYPE` | `bfloat16` | Blackwell 최적 |
| **캐싱** | `ENABLE_PREFIX_CACHING` | `true` | RAG prefix 재활용 |

### 주요 설정 근거

- **`gpu_memory_utilization=0.95`**: 모델이 ~7GB/GPU만 쓰므로, 나머지 ~24GB/GPU를 전부 KV cache로 활용. 총 ~92GB KV cache 확보.
- **`max_num_seqs=256`**: KV cache가 충분하므로 동시 시퀀스를 넉넉하게 설정.
- **`enable-prefix-caching`**: RAG 시스템 프롬프트가 동일할 때 KV cache를 재활용하여 prefill 시간 단축.
- **`NCCL_P2P_DISABLE=1`**: RTX 5090은 NVLink 없이 PCIe 연결이므로, P2P 비활성화로 안정성 확보.
- **`ipc: host`**: TP 통신에 shared memory 필요.

---

## 튜닝 가이드

### 동시성이 부족할 때
- `MAX_NUM_SEQS` ↑ (KV cache 여유 있으면)
- `MAX_NUM_BATCHED_TOKENS` ↑

### OOM 발생 시
- `GPU_MEMORY_UTILIZATION` ↓ (0.95 → 0.90)
- `MAX_MODEL_LEN` ↓ (8192 → 4096)

### Latency가 높을 때
- `MAX_NUM_SEQS` ↓ (배치 과부하 줄이기)
- Orchestrator에서 `max_tokens` ↓

### 2차 실험 비교용
- TP=2 vs TP=4 비교: `.env`에서 `TENSOR_PARALLEL_SIZE` 변경만으로 전환 가능
- 양자화 실험: `DTYPE=auto`로 바꾸고 AWQ 모델로 교체

---

## Orchestrator 연동

```python
VLLM_BASE_URL = "http://vllm:8000"  # Docker 네트워크 내부

async def call_vllm(messages: list, max_tokens: int = 256):
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            f"{VLLM_BASE_URL}/v1/chat/completions",
            json={
                "model": "Qwen3-14B",
                "messages": messages,
                "max_tokens": max_tokens,
                "stream": False,
            },
        )
        resp.raise_for_status()
        return resp.json()
```

Orchestrator compose에서 `depends_on` 설정:

```yaml
  orchestrator:
    depends_on:
      vllm:
        condition: service_healthy
    environment:
      - VLLM_BASE_URL=http://vllm:8000
```

---

## 오류 모드 & 트러블슈팅

| 증상 | 원인 | 대응 |
|------|------|------|
| OOM Kill | `gpu_memory_utilization` 너무 높음 | 0.95 → 0.90 |
| NCCL timeout | GPU간 통신 문제 | `NCCL_P2P_DISABLE=1` 확인, `ipc: host` 확인 |
| 모델 로딩 느림 | 14B × 4 GPU 분배 | `start_period` 늘리기 (180s → 300s) |
| `input too long` | 프롬프트 > `MAX_MODEL_LEN` | Orchestrator에서 컨텍스트 예산 제한 |
| Timeout | 큐 과부하 | `MAX_NUM_SEQS` ↓ 또는 `max_tokens` ↓ |

---

## 모니터링

### 주요 Prometheus 메트릭

```yaml
# prometheus.yml
scrape_configs:
  - job_name: vllm
    static_configs:
      - targets: ["vllm:8000"]
    metrics_path: /metrics
    scrape_interval: 15s
```

- `vllm:num_requests_running` — 처리 중인 요청 수
- `vllm:num_requests_waiting` — 대기 큐 길이
- `vllm:gpu_cache_usage_perc` — **KV cache 사용률 (핵심 지표)**
- `vllm:avg_generation_throughput_toks_per_s` — 초당 생성 토큰

---

## Done 기준 (Definition of Done)

- [x] OpenAI-compatible endpoint 동작 (`/v1/chat/completions`)
- [x] docker compose로 기동 가능 (TP=4)
- [x] 기본 파라미터 문서화 및 기록 가능
- [x] Orchestrator에서 스트리밍/비스트리밍 모두 정상
- [x] 헬스체크 설정 완료
- [x] Prometheus 메트릭 활성화
- [x] Prefix caching 활성화

---

## 파일 구조

```
vllm/
├── .env                    # 환경변수 (실험 기록용)
├── docker-compose.yml      # 독립 실행용 compose
├── compose-snippet.yml     # 전체 프로젝트 병합용
├── scripts/
│   ├── wait-for-vllm.sh    # 시작 대기 스크립트
│   └── smoke-test.sh       # 엔드포인트 검증
└── README.md               # 본 문서
```
