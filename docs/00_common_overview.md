# E2E RAG Capacity Test Spec (Docker-first)

- 문서 버전: v0.2
- 작성일: 2026-02-24
- 목표: **엔드투엔드(E2E) 기준**으로 “동시에 실제로 질문을 던지는 사용자(Active Users)”를 **최대한 많이** 수용할 수 있는지 정량화
- 전제: 로컬/온프레 환경에서 **8B~13B급 로컬 모델 + RAG** 구성, 성능은 “그럴듯하면 됨(최적화는 최소)”  
- 운영 감각: 실제 배포 수준의 느낌(로그/지표/에러 정책/컨테이너화)을 유지하되, 구현은 빠르게

---

## 0) 산출물(파일 구성)

이 스펙은 총 **6개 Markdown**으로 구성됩니다.

1. `docs/00_common_overview.md` (본 문서)  
2. `docs/01_component_vllm.md`
3. `docs/02_component_retrieval.md`
4. `docs/03_component_orchestrator.md`
5. `docs/04_component_measurement_locust.md`
6. `docs/05_component_frontend.md`

---

## 1) 시스템 개요

### 1.1 아키텍처(5 컴포넌트)
1) **vLLM (LLM Serving)**  
2) **Retrieval (Indexing + VectorDB)**  
3) **Orchestrator (RAG + vLLM 통합 API)**  
4) **Measurement (Locust E2E 부하/측정/리포트)**  
5) **Frontend (스트리밍 포함 UI, 데모/수동 확인용)**

### 1.2 온라인 요청 흐름(E2E)
`Frontend 또는 Locust → Orchestrator → (Retrieval) → vLLM → Orchestrator → Client`

> 이번 프로젝트에서는 “분리 벤치(LLM 단독 / Retrieval 단독)”는 필수 아님.  
> **E2E(Orchestrator 엔드포인트)만** 부하를 걸어 용량을 산출한다.

---

## 2) Docker-first 정책(강력 권장)

- 모든 컴포넌트는 **docker compose로 구동**한다.
- 테스트(Locust)도 로컬에서 돌리지 않고 **컨테이너로 실행**한다.
  - 이유: 재현성(환경 편차 제거), 네트워크/자원 격리, 리포트 수집 자동화

### 2.1 compose 기본 구조(권장)
- `vllm` (GPU 필요)
- `qdrant` (VectorDB)
- `orchestrator` (FastAPI 등)
- `frontend` (옵션)
- `locust` (필수: E2E 부하)
- (옵션) `prometheus`, `grafana`

---

## 3) 테스트 워크로드(질문 셋)

E2E 부하 테스트는 아래 질문 9개를 **반복적으로** 사용한다.  
(실제 사용 느낌을 위해 “유저별 셔플 + 순환(cycle)”로 분산시키는 것을 기본으로 함)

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

## 4) 성능 목표/판정 기준(SLO 템플릿)

> “최대한 많은 동시 사용자”가 목표이므로, 답변 길이/컨텍스트 길이를 통제하는 전제를 둔다.

### 4.1 기본 권장 제한(동시성 확보용)
- `max_tokens`: 256 (1차), 필요 시 128/256/512 3수준 실험
- `top_k`: 3~5 (기본 5)
- RAG 컨텍스트: “토큰 예산”으로 컷 (예: 2k~6k)

### 4.2 SLO(예시: 팀에서 고정)
- **오류율**: `fail_rate <= 0.5%`
- **p95 E2E latency**: `<= 8s` (비스트리밍 기준)
- **p95 TTFT**(스트리밍일 때): `<= 1.5s`
- 위 SLO가 깨지기 시작하는 직전의 사용자 수/요청률을 “한계치”로 기록

> SLO는 “테스트 목표(UX)”에 따라 조정 가능하지만, 실험 간 비교를 위해 **한 번 정하면 고정**한다.

---

## 5) “동시 사용자” 정의(테스트 관점)

- **Active Users**: Locust에서 설정한 virtual user 수(각 유저는 실제처럼 요청 → 응답대기 → think time → 다음 요청)
- **In-flight concurrency**: 특정 시점에 동시에 처리 중인 요청 수(서버 내부 큐/배치에 영향)

보고서에는 반드시 아래를 같이 기록:
- Active Users (Locust `-u`)
- Spawn rate (Locust `-r`)
- Think time 범위(예: 2~5초)
- p95/p99 latency + fail rate
- (가능하면) vLLM 메트릭(큐 길이/kv cache 등)

---

## 6) 실행 프로파일(권장 2종)

### P1. “최대 부하(Active user heavy)”
- think time: 1~3초
- `max_tokens=256`, `top_k=5`
- 목표: 어디서 깨지는지 빠르게 확인

### P2. “현실형(일반 사용자)”
- think time: 3~8초
- 나머지 동일
- 목표: 실제 운영에 가까운 동시 사용자 추정

---

## 7) 결과 산출물(필수)

- `locust` 결과(CSV/HTML)
  - RPS, p50/p95/p99 latency, fail rate
- 실험 스냅샷(설정 기록)
  - 모델/서빙 파라미터
  - RAG 파라미터(top_k, context budget)
  - Locust 파라미터(users, spawn rate, think time)
- 한 줄 결론
  - “SLO 만족 기준으로 Active Users = N (think time = X~Y초, max_tokens=Z, top_k=K)”

---

## 8) 최소 구현 체크리스트(빠르게 ‘그럴듯하게’)

- [ ] Orchestrator는 `/v1/chat/completions` **단일 진입점** 제공
- [ ] Retrieval은 “토큰 예산으로 컨텍스트 컷” 지원
- [ ] vLLM은 OpenAI compatible endpoint 제공
- [ ] Locust는 질문 9개를 셔플/순환하며 E2E로 부하
- [ ] 모든 서비스는 docker compose로 실행 가능
- [ ] 로그에 request_id 포함(문제 추적용)

---

## 9) 다음 문서
- vLLM 상세: `01_component_vllm.md`
- Retrieval 상세: `02_component_retrieval.md`
- Orchestrator 상세: `03_component_orchestrator.md`
- Locust 상세: `04_component_measurement_locust.md`
- Frontend 상세: `05_component_frontend.md`
