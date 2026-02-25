# Component Spec: Measurement (Locust E2E Load Test)

## 1) 목적
- “동시에 실제로 질문을 던지는 사용자(Active Users)”를 Locust로 생성한다.
- 목표는 **E2E 한계치**(SLO를 만족하는 최대 users/rps)를 찾는 것.

---

## 2) Docker 실행(강력 권장)
- Locust는 로컬에서 실행하지 않고 컨테이너로 실행한다.
- 오케스트레이터 URL은 compose 네트워크 내부 주소를 사용한다.

---

## 3) 워크로드(질문 9개)
아래 질문들을 테스트 프롬프트 셋으로 사용한다.

- HGPO, the patient vomited after 30 minutes, what should be done?
- HGPO pregnant woman, should a 50g or 75g solution be given?
- How to perform a fructose test?
- When the order is expired and the PERIM code is used, should NC and bio mail also be done as for FAIL or VOMIT?
- Where can I find the protocol for collecting scab samples?
- Patient wants to do a respiratory HP test, no test available at the center, what should I do?
- O'Sulivan test, where is the protocol?
- SIBO test procedure, what should I do?
- Steps to follow in case of failed sample collection

### 3.1 분산 방식(권장)
- “유저별 shuffle + cycle”  
  - 유저마다 질문 순서를 섞고, 리스트를 순환하며 계속 질문
  - 특정 질문 하나에 트래픽이 과도하게 몰리는 현상을 완화

---

## 4) 사용자 행동 모델(현실감 + 높은 부하)
### P1: Heavy Active Users(최대 부하)
- think time: 1~3초
- 목적: 한계 지점 빠르게 찾기

### P2: Normal Users(현실형)
- think time: 3~8초
- 목적: 실제 사용 추정

---

## 5) 테스트 파라미터(기본값 권장)
- `RAG_MODE=vector`
- `TOP_K=5`
- `MAX_TOKENS=256`
- `STREAM=false` (1차는 non-stream 권장: 측정 단순)
- `STREAM=true`는 2차(체감 UX + TTFT)용

---

## 6) 실행 예시(헤드리스)
```bash
locust -f locustfile.py \
  --host http://orchestrator:8080 \
  --headless -u 200 -r 20 -t 10m \
  --csv out/run1
```

- `-u`: Active Users
- `-r`: spawn rate(users/sec)
- `-t`: 테스트 시간
- `--csv`: 결과 저장

---

## 7) 판정 기준(SLO 템플릿)
- fail_rate <= 0.5%
- p95 latency <= 8s
- (stream일 때) p95 TTFT <= 1.5s

SLO가 깨지기 직전의 user 수를 “최대 동시 사용자(해당 프로파일 기준)”로 기록한다.

---

## 8) 리포트 산출물(필수)
- Locust CSV(또는 HTML 리포트)
- 실험 스냅샷(환경변수/모델/서빙 파라미터)
- 결론 1줄:
  - `ActiveUsers=N, think_time=a~b, top_k=k, max_tokens=t, rag_mode=vector, SLO=(...)`

---

## 9) Done 기준
- [ ] docker compose에서 locust 컨테이너 실행 가능
- [ ] 질문 9개를 사용하는 시나리오 구현
- [ ] 결과 파일(CSV/HTML) 자동 저장
- [ ] SLO 기반으로 최대 동시 사용자 산출 가능
