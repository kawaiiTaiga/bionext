# Retrieval Component

`docs/00_common_overview.md`, `docs/02_component_retrieval.md` 기준의 Retrieval 구현입니다.

## 구현 범위

- 오프라인 인덱싱: PDF 텍스트 추출 → 청킹 → 벡터화 → Milvus upsert
- 온라인 검색: `top_k`, `context_budget_tokens` 지원
- 인덱싱 리포트: 총 청크 수, 평균/최대 청크 길이, 소요시간 기록

## 청킹 전략

문서는 의료 절차 문서라서 단순 길이 분할만 쓰면 중요한 규칙(예: `30분 전/후`, `50g vs 75g`, `T0/T60/T120`)이 잘립니다.  
그래서 아래 순서로 청킹합니다.

1. 섹션 경계 우선 분할  
   - `4.1.`, `4.2.`, `4.7.6.` 같은 절 번호 기준으로 먼저 분해
2. 절차 단위 보존  
   - `1.`, `2.`, `•` 단계/불릿 경계를 유지
3. 길이 제한 보정  
   - `target 850 chars`, `max 980 chars`, `overlap 140 chars`
4. 질의 의도 태깅  
   - `hgpo`, `o'sullivan`, `vomit`, `perim`, `sibo`, `fructose`, `hp` 등 태그를 자동 부여

이 방식으로 question set(9개)의 핵심 엔티티를 chunk 경계에서 보존하도록 설계했습니다.

## 설치

```bash
cd retrieval
npm install --no-audit --no-fund --no-bin-links
```

## 로컬 실행

1) Milvus 실행

```bash
docker compose -f retrieval/docker-compose.yml up -d milvus
```

2) 인덱싱

```bash
cd retrieval
npm run index
```

3) 샘플 검색

```bash
cd retrieval
npm run query -- "HGPO, the patient vomited after 30 minutes, what should be done?"
```

4) 리포트 확인

```bash
cat retrieval/indexing_report.json
```

## Docker-first 인덱싱 실행

```bash
docker compose -f retrieval/docker-compose.yml up --build retrieval-indexer
```

## Orchestrator 연동 포인트

`src/retriever.js`의 `search(...)`를 호출하면 아래 형태를 반환합니다.

- `results[]` with `source_file`, `page`, `section`, `text`
- `used_tokens`
- `top_k`, `context_budget_tokens`

즉, Orchestrator에서 그대로 `rag.mode=vector` 구현에 연결할 수 있습니다.
