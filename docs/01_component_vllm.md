# Component Spec: vLLM (LLM Serving)

## 1) 목적
- 로컬 LLM(8B~13B)을 GPU에서 서빙한다.
- E2E 테스트에서 **가장 큰 병목**이 되는 컴포넌트이므로, 설정/관측/실패 모드를 명확히 한다.
- OpenAI-compatible endpoint로 Orchestrator가 호출한다.

---

## 2) API / 인터페이스
- `POST /v1/chat/completions`
  - OpenAI Chat Completions 형태(스트리밍 포함)
- (권장) `GET /health` 또는 `/v1/models`
- (가능하면) `GET /metrics` (Prometheus)

---

## 3) Docker 실행 원칙
- docker compose에서 `deploy.resources.reservations.devices` 또는 `--gpus all`로 GPU 할당
- 컨테이너는 “서빙만” 담당(인덱싱/검색/프롬프트 조립은 Orchestrator)

---

## 4) 필수 설정(환경변수/플래그)
> 아래는 “실험에서 반드시 기록해야 하는 값들”

- 모델
  - `MODEL_PATH` (로컬 경로 또는 볼륨 마운트)
  - `MODEL_NAME` (리포트 표기용)
- 컨텍스트/출력
  - `MAX_MODEL_LEN`
  - Orchestrator에서 `max_tokens`를 강제하되, vLLM도 상한을 둘 수 있음
- 성능/배치
  - `GPU_MEMORY_UTILIZATION`
  - `MAX_NUM_BATCHED_TOKENS` (chunked prefill/스케줄링 튜닝의 핵심 레버)
- 병렬화(멀티 GPU 시)
  - `TENSOR_PARALLEL_SIZE`
- 정밀도/양자화(가능 시)
  - `DTYPE` (fp16/bf16)
  - quantization 옵션(프로젝트 선택)

---

## 5) “그럴듯한 프로덕션” 운영 포인트
- 로그
  - 요청 단위로 request_id, latency, prompt_tokens, completion_tokens
- 타임아웃
  - Orchestrator에서 강제(서빙 단에서는 지나치게 길게 잡지 않기)
- 오류 모드
  - OOM / input too long / timeout / 5xx
  - OOM은 실험에서 중요: “어떤 설정에서 터지는지”가 한계치

---

## 6) Disaggregated Prefill(옵션)
- 이번 E2E 목표는 “최대 동시 사용자 수”이므로, 1차 릴리즈에서는 제외 가능.
- **2차 실험**: tail latency(특히 ITL p99)가 문제일 때만 고려.

---

## 7) Done 기준(Definition of Done)
- [ ] OpenAI-compatible endpoint 동작
- [ ] docker compose로 기동 가능
- [ ] 기본 파라미터(모델/len/배치)가 문서화 및 기록 가능
- [ ] Orchestrator에서 호출 시 스트리밍/비스트리밍 모두 정상
