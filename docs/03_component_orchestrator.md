# Component Spec: Orchestrator (RAG + vLLM API)

## 1) 목적
- E2E 테스트의 “단일 진입점”.
- 클라이언트(Frontend/Locust)는 **오직 Orchestrator만 호출**한다.
- Retrieval + Prompt 구성 + vLLM 호출 + 스트리밍 중계를 담당한다.

---

## 2) API 명세(권장: OpenAI 호환)

### 2.1 `POST /v1/chat/completions`
- Request: OpenAI Chat Completions 형식 + (선택) `rag` 확장 필드
- Response: OpenAI 형식(스트리밍 포함)

#### (권장) 확장 필드: `rag`
- `mode`: `"vector"` | `"fixed"`
- `top_k`: int (기본 5)
- `context_budget_tokens`: int (예: 2000~6000)
- `include_citations`: bool (테스트에서는 off 권장)

> fixed 모드는 “길이 통제용”: 검색 없이 고정 컨텍스트를 붙여 prefill 비용을 재현한다.  
> vector 모드는 실제 검색 결과를 붙여 “진짜 RAG E2E”를 재현한다.

---

## 3) 내부 동작(시퀀스)
1) request_id 생성(또는 전달받음) 후 로깅
2) `rag.mode`에 따라 컨텍스트 생성
   - vector: VectorDB top-k → 길이 컷(context_budget_tokens)
   - fixed: N 토큰(또는 N chars)짜리 텍스트 삽입
3) 시스템 프롬프트 + 유저 질문 + 컨텍스트로 messages 구성
4) vLLM `/v1/chat/completions` 호출
5) 스트리밍이면 chunk 단위 중계(TTFT 측정 가능)
6) 응답 반환

---

## 4) 테스트 워크로드(질문)
Orchestrator는 아래 질문을 처리할 수 있어야 한다(Locust가 반복 사용).

- HGPO, the patient vomited after 30 minutes, what should be done?
- HGPO pregnant woman, should a 50g or 75g solution be given?
- How to perform a fructose test?
- When the order is expired and the PERIM code is used, should NC and bio mail also be done as for FAIL or VOMIT?
- Where can I find the protocol for collecting scab samples?
- Patient wants to do a respiratory HP test, no test available at the center, what should I do?
- O'Sulivan test, where is the protocol?
- SIBO test procedure, what should I do?
- Steps to follow in case of failed sample collection

---

## 5) 성능을 위한 “프로덕션스러운” 정책(필수 최소)

### 5.1 출력 길이 제한
- `max_tokens` 상한을 Orchestrator에서 강제(테스트에서 변동 최소화)

### 5.2 컨텍스트 토큰 예산 컷
- `context_budget_tokens`를 넘기지 않도록:
  - top-k 결과를 우선순위대로 붙이되 초과 시 잘라낸다
- 목적: prefill 비용 통제 → 동시 사용자 수 최대화

### 5.3 타임아웃
- retrieval timeout (예: 1~2s)
- vLLM timeout (예: 30~60s, 실험 목적에 맞게)
- timeout 발생 시 504/503로 명확히 반환

### 5.4 백프레셔(권장)
- 테스트에서 “GPU 한계”를 보기 위해, Orchestrator에서 vLLM 호출 동시성을 제한할 수 있어야 함(ON/OFF)
- 초과 시 429 또는 503 반환(정책 고정)

---

## 6) 로깅/관측(최소)
요청별로 아래를 로그/메트릭에 남긴다:
- request_id
- rag.mode, top_k, context_budget_tokens
- prompt_tokens, completion_tokens(가능하면)
- latency_ms (total / retrieval / llm)
- status_code

---

## 7) Done 기준
- [ ] docker compose로 기동 가능
- [ ] `/v1/chat/completions` 단일 엔드포인트 제공
- [ ] streaming / non-streaming 모두 동작
- [ ] fixed/vector 모드 지원(테스트 편의)
- [ ] 질문 9개를 반복 처리해도 안정적으로 동작
