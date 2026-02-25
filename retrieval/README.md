# Retrieval Component (Milvus, Docker-first)

`docs/00`, `docs/02`, `project-structure.md` 기준으로 다른 컴포넌트와 연동되는 Retrieval 구조입니다.

## 구조

- `docker-compose.yml`: Milvus + index/query 작업 컨테이너
- `Dockerfile`: Python retrieval 이미지
- `src/`: 인덱싱/검색 코드
- `data/`: PDF 원본 문서
- `results/`: 인덱싱 리포트 산출물
- `.env`: retrieval 전용 설정

## 임베딩/GPU

- 모델: `intfloat/multilingual-e5-large` (EN query + FR 문서 대응)
- 벡터 차원: `1024`
- 기본 GPU 분배:
  - `RETRIEVAL_INDEXER_GPU_IDS=0,1`
  - `RETRIEVAL_QUERY_GPU_IDS=0`
- 인덱싱은 `passage:` prefix, 검색은 `query:` prefix를 사용

## 네트워크/연계

- Orchestrator -> Milvus 주소: `milvus:19530` (같은 `rag-network` 내부)
- 로컬 단독 실행 시 네트워크 먼저 생성:

```bash
docker network create rag-network
```

## 실행

```bash
cd retrieval
docker compose up -d milvus
docker compose run --rm retrieval-indexer
QUESTION="How to perform a fructose test?" docker compose run --rm retrieval-query
```

GPU 할당은 `retrieval/.env`에서 조정:

- `RETRIEVAL_INDEXER_GPU_IDS=0,1`
- `RETRIEVAL_QUERY_GPU_IDS=0`

## 주의

- 임베딩 모델/벡터 차원을 바꿨으면 기존 Milvus 컬렉션을 삭제하고 재인덱싱해야 합니다.

리포트:

```bash
cat retrieval/results/indexing_report.json
```

모델 캐시:

- `retrieval/results/hf_cache`에 저장되어 재실행 시 재다운로드를 줄입니다.
