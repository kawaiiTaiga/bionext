# Component Spec: Retrieval (Indexing + VectorDB)

## 1) 목적
- 문서 기반 RAG를 위한 검색 계층.
- 이번 프로젝트는 “정확도 최적화”가 아니라 **E2E 동시성/지연**이 핵심이므로,
  - 단순하지만 재현 가능한 인덱싱
  - 예측 가능한 컨텍스트 길이(토큰 예산 컷)
  - 안정적인 VectorDB
를 우선한다.

---

## 2) 구성(권장)
- VectorDB: milvus (docker)
- 임베딩:
  - 로컬 임베딩 모델 사용(정확도보다 성능/단순성)
  - 또는 인덱싱 시만 임베딩 생성(온라인은 cache/경량화)

---

## 3) 데이터 스키마(최소)
각 chunk는 다음을 포함:
- `id`: uuid
- `text`: chunk 본문
- `metadata`:
  - `source_file` (예: MO_PREA_078.pdf, MO_PREA_114.pdf)
  - `page` (가능하면)
  - `section` (선택)
  - `ingested_at`

---

## 4) 인덱싱(Offline Job)
### 4.1 요구사항
- PDF 폴더를 입력으로 받아 텍스트 추출 → 청킹 → 임베딩 → upsert
- 청킹은 단순 길이 기반으로 시작(예: 600~900 chars + overlap 100)
- 출력 리포트:
  - 총 청크 수
  - 평균/최대 청크 길이
  - 인덱싱 소요시간

### 4.2 Done 기준
- [ ] docker compose 환경에서 인덱싱 컨테이너(또는 일회성 job) 실행 가능
- [ ] qdrant 컬렉션에 데이터 적재 확인
- [ ] 샘플 query로 top-k 결과가 반환됨

---

## 5) 온라인 검색(Orchestrator 내부 또는 별도 서비스)
이번 프로젝트는 “E2E만”이 목적이므로:
- retrieval은 Orchestrator 내부 라이브러리로 포함해도 OK
- 다만 다음 2가지는 반드시 지원:
  1) `top_k` 조절
  2) `context_budget_tokens` 또는 “최대 길이”로 컷

---

## 6) 성능/안정성 포인트(테스트 관점)
- 컨텍스트가 길어질수록 prefill 비용이 커져 동시성 급락 → **토큰 예산 컷은 필수**
- 검색 latency가 문제가 되면:
  - top_k를 줄이거나
  - rerank를 끄고(있다면)
  - 임베딩을 캐시
