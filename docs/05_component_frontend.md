# Component Spec: Frontend (Chat UI)

## 1) 목적
- 데모/수동 확인용 UI
- 스트리밍 UX 확인(TTFT 체감)
- 단, 성능 측정의 “정량 결과”는 Locust가 담당한다.

---

## 2) 원칙
- Frontend는 vLLM을 직접 호출하지 않는다.
- **오직 Orchestrator만 호출**한다.
  - 이유: RAG 정책, 길이 제한, 관측/로그, 오류 정책을 단일화

---

## 3) 기능 요구사항(최소)
- 채팅 입력/출력
- 스트리밍 출력(토큰/청크 단위)
- 설정 패널(테스트 편의):
  - rag_mode (vector/fixed)
  - top_k
  - max_tokens
  - stream on/off
- 결과 표시:
  - 응답 텍스트
  - (옵션) citations(근거) 표시

---

## 4) 비기능(테스트 목적)
- 인증: 생략 가능(필요 시 간단 토큰)
- 로그: 콘솔에 request_id 정도만 출력해도 충분
- 성능: 프론트는 병목이 되지 않게 단순하게

---

## 5) Docker
- 정적 호스팅(nginx) 또는 간단한 node dev server
- 환경변수로 Orchestrator base URL 설정

---

## 6) Done 기준
- [ ] 브라우저에서 질문 입력 → 응답 표시
- [ ] 스트리밍 모드 시 점진적으로 표시
- [ ] Orchestrator만 호출
