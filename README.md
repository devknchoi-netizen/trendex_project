# trendex-dashboard

ETF/지수 트렌드 시각화 및 AI 기반 시장 요약 대시보드 (DevOps 인프라 프로젝트)

`feature/was`(신윤모 담당: 지수 시세 연동 + AI 시장 요약)와 `feature/data-db`(김태원 담당:
ETF DB 파이프라인 — `feature/was`에 그대로 반영되어 있음)를 `prototype-v2`의 `apps/` 배치
구조에 맞춰 재구성했다.

## 폴더 구조

```
apps/
  was/     → WAS/백엔드 API (신윤모 담당: KIS 지수 직접 호출 + Bedrock 시장 요약)
  api/     → ETF DB 조회 API (김태원 담당: MySQL etf DB, api/main.py)
    db/    → CSV → DB 적재/변환 파이프라인 (load_etf.py, transform.py)
  web/     → nginx: 정적 프론트 + /api(김태원), /api/v1(신윤모) 프록시
  batch/   → KRX ETF 데이터 자동 수집 배치 (crawler/, 진행 중)
data/      → KRX 원본 CSV 스냅샷 (날짜별 폴더, 커밋 대상)
infra/     → Terraform (EKS, RDS, ECR 등)
k8s/       → K8s manifest 템플릿
```

## 아키텍처

```
브라우저 → nginx(web, :8080)
             ├─ /              → 정적 파일 (apps/web/)
             ├─ /api/v1/...    → was(FastAPI, :8000) — KIS/Bedrock
             └─ /api/...       → api(FastAPI, :8001) — ETF DB 조회

was  : KIS 지수 API 직접 호출(TTLCache) + Bedrock 요약 배치(24h 주기 + 즉시 1회)
       국내 지수(KOSPI/KOSDAQ/KOSPI200) 분봉 히스토리는 api가 쓰는 MySQL(etf DB)에
       index_history 테이블만 추가해서 공유
api  : ETF 목록/랭킹/신규상장/트리맵 등 DB 조회 (MySQL etf DB)
batch: data/의 CSV를 KRX Data Marketplace에서 자동 수집 (pykrx 사용, KRX_ID/KRX_PW 필요)
```

## 실행 방법 (로컬, docker compose)

```bash
docker compose up -d db                                  # MySQL 먼저
docker compose --profile tools run --rm loader            # data/의 CSV를 etf 테이블로 1회 적재
docker compose up -d --build                               # was/api/web 전체 기동
```

- `apps/was/.env` 필요 (`.env.example` 참고): `KIS_APP_KEY`, `KIS_APP_SECRET`.
  Bedrock 등 AWS 호출은 `~/.aws` 자격증명을 컨테이너에 마운트해서 재사용.
- `apps/batch/.env` (`.env.example` 참고): `KRX_ID`, `KRX_PW` — KRX 자동 수집을 쓸 때만 필요.

확인:
- `http://localhost:8080` — 대시보드
- `http://localhost:8000/docs` — was Swagger
- `http://localhost:8001/docs` — api Swagger
- `http://localhost:8000/health/live`, `/health/ready`, `/metrics`

## 담당 범위 / 작업 내역

### was (KIS + Bedrock)
- FastAPI 기반 `was` 서비스: KIS Open API로 국내 지수(KOSPI/KOSDAQ/KOSPI200) 및
  해외 지수(DOW/NASDAQ/S&P500/필라델피아반도체/상해종합) 시세 조회, TTLCache로 캐싱
- 해외지수 종목코드: `.DJI`(DOW), `COMP`(NASDAQ), `SPX`(S&P500), `SOX`(필라델피아반도체),
  `SHANG`(상해종합)
- Bedrock으로 AI 시장 요약 생성, 스케줄러로 24시간 주기 배치 실행 (+ 기동 시 즉시 1회),
  수동 재실행용 `/internal/summary/run` 엔드포인트 제공
- Bedrock 모델은 `ap-southeast-1` 리전에서 on-demand 지원되는
  `claude-3-5-sonnet-20240620-v1:0`을 직접 지정 (cross-region inference profile은
  계정 IAM 정책상 막힌 리전으로 라우팅될 수 있어 미사용)
- `/health/live`, `/health/ready`, `/metrics`(Prometheus) 제공
- KIS 분봉 응답(최근 100분)을 그대로 노출하는 `/api/v1/index/series` 엔드포인트,
  스케줄러가 10분마다 폴링해 하루 전체(09:00~) 분봉을 이어붙여 api의 MySQL(`etf` DB)에
  `index_history` 테이블로 저장 (api의 기존 테이블/코드는 수정하지 않음)

### api + db (ETF DB)
- ETF 목록/랭킹/신규상장/트리맵 조회 API (`apps/api/api/main.py`)
- `apps/api/db/`: `data/<날짜>/`의 원본 CSV(basic/sise/상품검색)를 병합·가공해 `etf`
  테이블에 적재 (`load_etf.py`, `transform.py`)

### web (프론트)
- `etf_dashboard.html` / `etf_detail.html` / `etf_explorer.html`: 지수 카드와 AI 시장
  요약 섹션은 실제 API 연동, 트리맵/랭킹/신규상장 등 DB 기반 위젯은 api 조회 결과 사용
- nginx에서 `/api/v1/`(was)과 `/api/`(api)를 경로 기준으로 분기

### batch — KRX 데이터 자동 수집 (진행 중)
- 수동으로 받던 ETF CSV(`basic_`, `sise_`, `상품검색.csv`) 중 `basic_`/`sise_` 두 파일을
  오픈소스 라이브러리 `pykrx`로 자동화. KRX Data Marketplace 정회원 로그인
  (`KRX_ID`/`KRX_PW`) 필요
- pykrx의 저수준 클래스(`ETF_전종목기본종목`, `전종목시세_ETF`)를 사용하고 컬럼명을
  원본 CSV 헤더와 동일하게 매핑 — `apps/api/db/transform.py`는 수정 없이 그대로 호환
- `상품검색.csv`(분류체계/수익률/추적오차/괴리율/변동성)는 pykrx가 지원하지 않아 미해결

## 브랜치 규칙
- 각자 담당 브랜치에서 작업 → PR 생성 → 본인이 리뷰 후 main 병합
