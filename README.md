# RAG Capacity Test (Milvus)

컴포넌트 독립 + 루트 통합 include 구조입니다.

## 디렉터리

- `vllm/`
- `retrieval/` (Python, Milvus)
- `orchestrator/`
- `locust/`
- `frontend/`
- `monitoring/`
- `models/`, `results/`

## 공통 네트워크 생성

```bash
docker network create rag-network
```

## 컴포넌트 독립 실행 예시

```bash
cd retrieval && docker compose up -d milvus
cd retrieval && docker compose run --rm retrieval-indexer
cd orchestrator && docker compose up -d
cd locust && docker compose up --build locust
```

## 루트 통합 실행

```bash
cp .env.example .env
docker compose up -d
cd retrieval && docker compose run --rm retrieval-indexer
```

## 권장 GPU 분배

- Retrieval indexing: GPU `0,1` (필요 시)
- Orchestrator embedding: GPU `0` (필요 시)
- vLLM serving: GPU `all` (기본)

설정은 `.env.example` 값을 참고해서 `.env`에서 조정합니다.

## 서비스 주소

- Orchestrator -> vLLM: `http://vllm:8000`
- Orchestrator -> Milvus: `milvus:19530`
- Locust -> Orchestrator: `http://orchestrator:8080`
- Frontend -> Orchestrator: `http://orchestrator:8080`
