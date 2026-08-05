# TrendeX — 백엔드

## 프로젝트 개요

ETF/지수 트렌드 시각화 및 AI 기반 시장 요약 대시보드.
국내 주요 지수·ETF 가격을 배치로 수집·분석하고, 섹터별 수익률과
LLM 기반 시장 요약을 대시보드로 제공한다.

- 기간: 2026-08-01 ~ 08-07 (발표 08-05~07)
- 이 프로젝트의 **1차 목표는 DevOps/인프라 역량 증명**이다.
  기능의 화려함보다 K8s 배포·모니터링·CI/CD가 평가 대상.

## 내 담당 (신윤모)

1. **분석 계층** — 적재된 원시 시세를 분석 가능한 형태로 가공 (배치)
2. **백엔드 API** — FastAPI. 분석 결과 조회/조립
3. **Bedrock 연동** — 시장 요약 생성 (배치에서 호출)

담당 아님: 시세 수집(김태원), 인프라/IaC(장주현), 모니터링(최권능)

## 아키텍처 원칙

### 무거운 계산은 전부 배치로

```
CronJob(수집, 김태원)  →  prices 테이블
CronJob(분석, 나)      →  metrics/correlation/summary 테이블
FastAPI(나)            →  결과 테이블 조회만
```

**API 요청 시점에 계산하지 않는다.** 상관행렬은 O(n²)이라
요청마다 돌리면 응답이 초 단위가 된다.

**Bedrock도 API 요청 시점에 호출하지 않는다.** 배치가 하루 1회
생성해 `market_summary` 테이블에 저장하고, API는 읽기만 한다.

### 데이터가 하루 1회만 바뀐다

TTL 캐싱을 적극 사용. `cachetools.TTLCache(ttl=3600)` +
`Cache-Control: public, max-age=3600` 헤더.

## 테이블

```sql
-- 원시 (김태원 담당, 스키마 합의 필요)
prices(code, date, close, volume)

-- 분석 결과 (내 배치가 생성)
metrics_daily(code, date, ret_1d, vol_20d)
sector_returns(sector, period, ret, as_of)
correlation(window, code_a, code_b, corr, as_of)   -- 롱 포맷 (행렬 아님)
market_summary(period, summary_text, payload, created_at)
```

`correlation`을 롱 포맷으로 두는 이유: 중복 ETF 탐지가 쿼리 한 줄로 끝난다.

```sql
SELECT code_a, code_b, corr FROM correlation
WHERE window = 60 AND corr > 0.95 AND as_of = :latest
```

## 엔드포인트

```
GET /health/live                      liveness (의존성 검사 없음)
GET /health/ready                     readiness (DB SELECT 1 포함)
GET /metrics                          Prometheus

GET /api/v1/etfs
GET /api/v1/prices?code=&from=&to=
GET /api/v1/sectors/returns?period=1w
GET /api/v1/correlation?window=60
GET /api/v1/correlation/duplicates    corr > 0.95 쌍
GET /api/v1/summary/latest            배치 생성 텍스트 조회
```

## 반드시 지킬 것

### 상관계수는 가격이 아니라 수익률로

```python
# 틀림 — 공통 추세 때문에 대부분 0.9 넘게 나옴 (허위 상관)
corr = prices.corr()

# 맞음
corr = prices.pct_change().corr()
```

### liveness를 DB에 의존시키지 않는다

DB가 잠깐 끊겼을 때 K8s가 멀쩡한 Pod을 계속 죽인다.
liveness는 프로세스 생존만, readiness가 의존성을 본다.

### resources.requests 필수

없으면 CPU 기반 HPA가 동작하지 않는다.

```yaml
resources:
  requests: {cpu: 100m, memory: 128Mi}
  limits:   {memory: 512Mi}
```

### HPA scaleDown 안정화 시간

기본 5분이라 데모 중에 축소가 안 보인다. 시연용으로 줄일 것.

```yaml
behavior:
  scaleDown:
    stabilizationWindowSeconds: 30
```

### 메트릭 노출

```python
from prometheus_fastapi_instrumentator import Instrumentator
Instrumentator().instrument(app).expose(app)
```

최권능님이 이 엔드포인트를 Grafana에 연결한다. 팀 인터페이스이므로
초반에 붙이고 공유할 것.

### graceful shutdown

배포 때마다 에러가 몇 건씩 나는 걸 막는다.

## 프론트엔드

Streamlit이 아니라 **정적 HTML/CSS/JS**로 확정.
`etf_detail.html` 등이 이미 프로토타입으로 존재하며, 현재는
시드 기반 의사난수로 가짜 데이터를 생성 중이다.
남은 작업은 그 생성부를 `fetch('/api/v1/...')`로 교체하는 것.

정적 파일이라 stateless → nginx Pod으로 자유롭게 수평 확장 가능.
(Streamlit이었다면 세션 상태 때문에 replica 1 고정이 필요했음)

## 기술 스택

Python 3.11+ / FastAPI / PostgreSQL / pandas / Docker /
Kubernetes / AWS Bedrock (ap-northeast-2)

Kafka·Redis Streams 같은 스트리밍 큐는 **쓰지 않는다.**
일 1회 배치 구조라 불필요.

## 개발 순서

1. `docker-compose.yml` — Postgres + API + 정적 프론트
2. 스키마 + 더미 데이터로 전 구간 동작 확인
3. 분석 배치 스크립트 (수익률 → 변동성 → 상관행렬 → 적재)
4. API 엔드포인트 + 캐싱
5. Bedrock 요약 배치
6. Dockerfile / k8s manifest / GitHub Actions (각자 작성이 팀 원칙)

**로컬에서 전부 돌아가는 상태를 먼저 만들고 클러스터에 올린다.**
로직 버그와 인프라 문제가 섞이면 원인 추적이 불가능해진다.

## 주의

- `.env`, `*.pem`, `*.csv`, `data/` 는 `.gitignore`에 반드시 포함
- 한 번 커밋된 시크릿은 히스토리에서 사라지지 않는다
- AWS 자격증명은 코드에 절대 넣지 않고 환경변수/Secret으로
