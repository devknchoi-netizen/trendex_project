# trendex-dashboard

ETF/지수 트렌드 시각화 및 AI 기반 시장 요약 대시보드 (DevOps 인프라 프로젝트)

이 문서는 `feature/was` 브랜치(신윤모 담당: 지수 시세 연동 + AI 시장 요약)의
작업 내용을 정리한다.

## 담당 범위

- **KIS(한국투자증권) Open API** 직접 호출 — 국내/해외 지수 시세
- **AWS Bedrock**을 이용한 AI 시장 요약 배치
- DB 조회(ETF 목록/랭킹/트리맵)는 김태원님 담당 — 건드리지 않음

## 아키텍처

```
브라우저 → nginx(web, :8080)
             ├─ /              → 정적 파일 그대로 응답 (frontend/)
             ├─ /api/v1/...    → was(FastAPI, :8000) — 내 KIS/Bedrock
             └─ /api/...       → api(FastAPI, :8001) — 김태원님 DB 조회

was            : KIS 지수 API 직접 호출(TTLCache) + Bedrock 요약 배치(24h 주기 + 즉시 1회)
                  국내 지수(KOSPI/KOSDAQ/KOSPI200) 분봉 히스토리는
                  김태원님의 MySQL(etf DB)에 index_history 테이블만 추가해서 공유
api + db        : 김태원님 담당 (MySQL etf DB, api/main.py) — 그대로 둠
```

## 실행 방법

```bash
docker compose up -d db                                  # MySQL 먼저
docker compose --profile tools run --rm loader            # data/의 CSV를 etf 테이블로 1회 적재
docker compose up -d --build                               # 전체 기동
```

`backend/.env` 필요 (`.env.example` 참고): `KIS_APP_KEY`, `KIS_APP_SECRET`.
Bedrock/DynamoDB 등 AWS 호출은 `~/.aws` 자격증명을 컨테이너에 마운트해서 재사용.

## 작업 내역

### 백엔드 (KIS + Bedrock)
- FastAPI 기반 `was` 서비스 구축: KIS Open API로 국내 지수(KOSPI/KOSDAQ/KOSPI200) 및
  해외 지수(DOW/NASDAQ/S&P500/필라델피아반도체/상해종합) 시세 조회, TTLCache로 캐싱
- 해외지수 종목코드 확정: `.DJI`(DOW), `COMP`(NASDAQ), `SPX`(S&P500), `SOX`(필라델피아반도체),
  `SHANG`(상해종합)
- Bedrock으로 AI 시장 요약 생성, 스케줄러로 24시간 주기 배치 실행 (+ 기동 시 즉시 1회),
  수동 재실행용 `/internal/summary/run` 엔드포인트 제공
- Bedrock 모델은 `ap-southeast-1` 리전에서 on-demand 지원되는
  `claude-3-5-sonnet-20240620-v1:0`을 직접 지정 (cross-region inference profile은
  계정 IAM 정책상 막힌 리전으로 라우팅될 수 있어 미사용)
- `/health/live`, `/health/ready`, `/metrics`(Prometheus) 제공

### 지수 인트라데이 차트
- KIS 분봉 응답(최근 100분)을 그대로 노출하는 `/api/v1/index/series` 엔드포인트 추가
- 스케줄러가 10분마다 폴링해 하루 전체(09:00~) 분봉을 이어붙여 저장
- 저장소는 김태원님의 MySQL(`etf` DB)에 `index_history` 테이블을 추가하는 방식으로 구현
  (그의 기존 테이블/코드는 수정하지 않음)

### 프론트 연동
- 김태원님의 `front/*.html`을 `frontend/`로 가져와, 지수 카드와 AI 시장 요약 섹션만
  실제 API에 연동. 트리맵/랭킹/신규상장 등 DB 기반 위젯은 원본 그대로 유지
- nginx에서 `/api/v1/`(was)과 `/api/`(김태원님 api)를 경로 기준으로 분기

### 인프라
- `docker-compose.yml`: `db`(MySQL, 김태원님) + `api`(김태원님) + `was`(신윤모) + `web`(nginx) +
  `loader`(CSV 최초 적재용, `--profile tools`) 구성
- `backend/.env`, `crawler/.env`는 gitignore 처리, `.env.example`로 템플릿만 커밋

### KRX 데이터 자동 수집 (`crawler/`, 진행 중)
- 김태원님이 수동으로 받던 ETF CSV(`basic_`, `sise_`, `상품검색.csv`) 중 `basic_`/`sise_`
  두 파일을 오픈소스 라이브러리 `pykrx`로 자동화. KRX Data Marketplace 정회원 로그인
  (`KRX_ID`/`KRX_PW`) 필요
- pykrx의 저수준 클래스(`ETF_전종목기본종목`, `전종목시세_ETF`)를 사용하고 컬럼명을
  원본 CSV 헤더와 동일하게 매핑 — 김태원님의 `db/transform.py`는 수정 없이 그대로 호환
- `상품검색.csv`(분류체계/수익률/추적오차/괴리율/변동성)는 pykrx가 지원하지 않아 미해결
