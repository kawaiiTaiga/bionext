# 프로젝트 구조 (컴포넌트별 독립)

```
rag-capacity-test/
│
├── docker-compose.yml          # 루트: 전체 서비스 통합 (각 컴포넌트 compose를 include)
├── .env                        # 루트: 공통 환경변수 + 컴포넌트별 오버라이드
│
├── docs/                       # 스펙 문서
│   ├── 00_common_overview.md
│   ├── 01_component_vllm.md
│   ├── 02_component_retrieval.md
│   ├── 03_component_orchestrator.md
│   ├── 04_component_measurement_locust.md
│   └── 05_component_frontend.md
│
├── vllm/                       # ① vLLM (LLM Serving)
│   ├── docker-compose.yml      #    독립 실행 가능
│   ├── .env
│   └── scripts/
│       ├── wait-for-vllm.sh
│       └── smoke-test.sh
│
├── retrieval/                  # ② Retrieval (Indexing + VectorDB)
│   ├── docker-compose.yml      #    milvus + 인덱싱 스크립트
│   ├── .env
│   ├── Dockerfile
│   ├── src/
│   ├── data/                   #    문서 원본
│   └── results/                #    인덱싱 리포트
│
├── orchestrator/               # ③ Orchestrator (RAG + vLLM 통합)
│   ├── docker-compose.yml
│   ├── .env
│   ├── Dockerfile
│   ├── src/
│   └── requirements.txt
│
├── locust/                     # ④ Measurement (E2E 부하 테스트)
│   ├── docker-compose.yml
│   ├── .env
│   ├── Dockerfile
│   ├── locustfile.py
│   └── questions.json          #    질문 9개
│
├── frontend/                   # ⑤ Frontend (데모/수동 확인용)
│   ├── docker-compose.yml
│   ├── Dockerfile
│   └── src/
│
├── monitoring/                 # (옵션) Prometheus + Grafana
│   ├── docker-compose.yml
│   ├── prometheus.yml
│   └── grafana/
│       └── dashboards/
│
├── models/                     # 모델 가중치 (git-ignore, 볼륨 마운트용)
│   └── .gitkeep
│
└── results/                    # 실험 결과 (locust CSV/HTML, 스냅샷)
    └── .gitkeep
```

---

## 핵심 원칙

### 1. 각 컴포넌트는 독립 실행 가능

```bash
# vLLM만 따로 띄워서 테스트
cd vllm && docker compose up -d

# Retrieval만 따로
cd retrieval && docker compose up -d
```

### 2. 루트 compose에서 include로 합치기

```yaml
# rag-capacity-test/docker-compose.yml

include:
  - path: ./vllm/docker-compose.yml
  - path: ./retrieval/docker-compose.yml
  - path: ./orchestrator/docker-compose.yml
  - path: ./locust/docker-compose.yml
  # - path: ./frontend/docker-compose.yml     # 옵션
  # - path: ./monitoring/docker-compose.yml   # 옵션

networks:
  rag-network:
    name: rag-network
    driver: bridge
```

전체를 한 번에 올릴 때:

```bash
# 루트에서 전체 기동
docker compose up -d

# 부하 테스트만
docker compose up locust
```

### 3. 네트워크 규칙

모든 컴포넌트의 compose에서 동일한 **external 네트워크** 사용:

```yaml
# 각 컴포넌트의 docker-compose.yml 하단
networks:
  rag-network:
    external: true
```

독립 실행 시에는 네트워크를 먼저 생성:

```bash
docker network create rag-network
cd vllm && docker compose up -d
```

### 4. .env 우선순위

- 루트 `.env` → 공통 설정 (포트, 네트워크명, 모델 경로 등)
- 컴포넌트별 `.env` → 해당 서비스 전용 설정
- 루트에서 `include`로 합칠 때 루트 `.env`가 우선 적용됨

### 5. 서비스 간 참조

| From | To | 주소 |
|------|----|------|
| Orchestrator | vLLM | `http://vllm:8000` |
| Orchestrator | Milvus | `milvus:19530` |
| Locust | Orchestrator | `http://orchestrator:8080` |
| Frontend | Orchestrator | `http://orchestrator:8080` |
| Prometheus | vLLM | `http://vllm:8000/metrics` |

---

## 팀 작업 분담

각자 자기 폴더만 작업하면 되고, 루트 compose는 마지막에 한 명이 정리:

| 폴더 | 담당 | 상태 |
|------|------|------|
| `vllm/` | (나) | ✅ 완료 |
| `retrieval/` | 다른 친구 | 🔧 진행중 |
| `orchestrator/` | 다른 친구 | 🔧 진행중 |
| `locust/` | 다른 친구 | 🔧 진행중 |
| `frontend/` | 다른 친구 | 🔧 진행중 |
| 루트 compose | 마지막 통합 | ⏳ 대기 |
