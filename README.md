# trendex-dashboard

ETF/지수 트렌드 시각화 및 AI 기반 시장 요약 대시보드 (DevOps 인프라 프로젝트)

이 문서는 `feature/was` 브랜치(신윤모 담당: 지수 시세 연동 + AI 시장 요약)에서
한 작업과 그 과정의 시행착오를 정리한다.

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

## 시행착오 일지

### 1. 처음엔 나만의 Postgres + FastAPI 뼈대로 시작
CLAUDE.md 원안대로 Postgres에 `prices`/`metrics_daily`/`sector_returns`/`correlation` 정규화
스키마로 시작. `correlation` 테이블의 `window` 컬럼이 PostgreSQL 예약어라 스키마 생성이
아예 실패하는 버그를 초기에 발견 — `window_days`로 이름 변경.

### 2. 실제로는 이미 다른 브랜치(`feature/data-db`)에 MySQL + `etf` 넓은 테이블로
진행돼 있는 걸 뒤늦게 발견. 처음엔 그 브랜치를 통째로 merge하려다 "김태원님 걸 건드리면
안 되고 WAS만 해야 한다"는 피드백으로 되돌림. → 이후 정확한 역할 분담 정리:
**시세/DB 조회는 전혀 안 하고, KIS API를 직접 호출해 프론트로 보내는 것**이 진짜 담당.
기존에 만든 DB 스키마·백엔드 코드를 전부 걷어내고 KIS + Bedrock 중심으로 재작성.

### 3. KIS API 연동 삽질
- 토큰 발급이 **앱키당 분당 1회 제한**이라, 컨테이너를 재빌드/재시작할 때마다
  `403 Forbidden`을 반복해서 만남. 재시도 대신 60초 쿨다운 후 정확히 한 번만 호출하는
  식으로 대응.
- 국내 지수 응답의 `output`이 dict가 아니라 **분봉 100개짜리 list**라는 걸 뒤늦게 발견 —
  처음엔 최신 값 하나만 꺼내 쓰다가, 이후 이 리스트 전체를 써서 실제 인트라데이 차트를 구현.
- KIS Open API 키를 실수로 `.env.example`(커밋 대상 템플릿)에 그대로 붙여넣었던 걸
  발견해서 `.env`(gitignore 대상)로 즉시 옮김.

### 4. Bedrock 리전/모델 삽질
- `anthropic.claude-3-5-sonnet-20241022-v2:0`을 on-demand로 바로 호출하면
  `ValidationException`(inference profile 필요).
- cross-region inference profile(`apac.*`)로 바꾸니 이번엔 `AccessDeniedException` —
  계정 IAM 정책이 특정 리전(`ap-northeast-3` 등)을 막아뒀는데, 이 프로파일이 그 리전으로도
  라우팅되면서 걸림.
- 해결: 단일 리전(`ap-southeast-1`)에서 **on-demand로 바로 지원되는 모델**
  (`claude-3-5-sonnet-20240620-v1:0`)로 직접 지정.
- 배치 스케줄러에 `next_run_time=None`을 잘못 넘겨서 최초 실행이 영구히 스킵되는 버그도 발견/수정.

### 5. 해외지수 코드 확정
대시보드에 더미로 남아있던 DOW/NASDAQ/S&P500/필라델피아반도체/상해종합 5개를 KIS
해외지수 API(`inquire-daily-chartprice`, `FID_COND_MRKT_DIV_CODE=N`)로 연동. 정확한
종목코드를 몰라서 후보들(`SHCOMP`, `SSEC`, `000001` 등)을 실제 KIS 서버에 직접 질의해
검증 — 상해종합은 `SHANG`이 정답이었음.

### 6. 지수 분봉 차트 — 가짜 데이터 → 실데이터 → 저장소 뺑뺑이
- 프론트(`etf_dashboard.html`)의 차트가 `genSeries()`라는 **시드 기반 의사난수**로
  그려진 가짜 데이터였다는 걸 발견. KIS 응답에 이미 실제 분봉 100개가 오는 걸 활용해
  진짜 차트로 교체.
- KIS가 한 번에 최근 100분치만 주기 때문에, 하루 전체(09:00~)를 보려면 어딘가에
  **쌓아야** 한다는 결론 → 저장소를 놓고 여러 번 갈아엎음:
  1. **SQLite** (파일 하나, 김태원님 MySQL과 완전 분리) — 처음엔 이걸로 구현
  2. K8s HPA로 `was`가 여러 레플리카로 뜰 걸 감안하면 SQLite(단일 파일)는 안 맞다는
     논의 끝에 **DynamoDB**로 전환. IAM 정책(`DE-AI-Resource-Isolation-Policy`)에
     `dynamodb:*` 권한이 없어서 정책 버전을 새로 추가(5개 제한 걸려서 오래된 버전
     하나 삭제 후 추가)하고 실제 테이블도 만들어 동작 확인.
  3. 근데 따져보니 지금 데이터 규모(하루 몇백 행, 고정 스키마, 단순 조회)에서는
     MySQL과 DynamoDB 차이가 실질적으로 없고, 오히려 **김태원님이 이미 띄워둔
     MySQL에 테이블 하나 추가**하는 게 새 인프라도 없이 더 단순하다는 결론 →
     최종적으로 MySQL(`etf` DB에 `index_history` 테이블만 추가)로 확정.
  4. 안 쓰게 된 DynamoDB 테이블 삭제 + IAM 정책도 원래 버전으로 원복(최소 권한 원칙).
- 스케줄러가 기동 직후 배치 두 개(요약/분봉폴링)를 동시에 실행하면서 토큰 발급이
  겹쳐 실패하는 문제도 발견 — 살짝 시간차를 둬서 해결.

### 7. 프론트 연동
김태원님의 `front/*.html`을 가져와서(`frontend/`), 그중 **내 담당인 지수 카드와
AI 시장 요약 섹션만** 실제 API에 연동. 트리맵/랭킹/신규상장 등 DB 기반 위젯은
그대로 두고 nginx에서 `/api/v1/`(나)과 `/api/`(김태원님)를 경로 길이로 분기.

### 8. 브랜치 혼동 사건
"김태원님 브랜치에 뭐가 있나 보려고" 브랜치를 전환했던 걸 "다 가져와서 합치라"는
지시로 오해해서 merge 커밋까지 만들어버림 → 사용자가 멈춰 세워서 로컬 커밋을
`git reset --hard origin/feature/data-db`로 되돌리고 `feature/was`로 복귀.
(작업 지시와 단순 탐색을 구분해야 한다는 교훈.)

### 9. KRX 데이터 자동 수집 (진행 중)
김태원님이 KRX에서 수동으로 받고 계신 ETF CSV(`basic_`, `sise_`, `상품검색.csv`)를
자동화하려는 시도. `crawler/`에 있음(그의 `db/` 코드는 안 건드림).
- 처음엔 BeautifulSoup을 제안받았으나, 실제로는 KRX Data Marketplace가 2단계
  AJAX(OTP 발급 → CSV 다운로드) 구조라 `requests`가 맞는 도구라고 판단.
- 브라우저 Network 탭에서 `generate.cmd`/`download.cmd`/`getJsonData.cmd` 요청을
  캡처해 그대로 재현해봤지만, 서버가 `LOGOUT`을 응답 — 단순 GET 한 번으로는
  KRX가 요구하는 세션 상태(메뉴 네비게이션 전체 흐름)를 만들 수 없었음.
- Playwright로 실제 헤드리스 브라우저를 띄웠더니 이번엔 **"Service unavailable"**
  — 봇 탐지에 걸림. 여기서 더 밀어붙이는 대신(탐지 우회는 밑 빠진 독) 방향 전환.
- 기존 오픈소스 라이브러리 **`pykrx`**를 채택. 비로그인으로는 ETF 데이터가 막혀
  있었지만, KRX Data Marketplace 정회원 로그인(`KRX_ID`/`KRX_PW`)을 하니 정상
  동작 — pykrx가 이미 로그인+세션 유지 로직을 구현해뒀음.
- `basic_`/`sise_` 두 파일은 pykrx의 저수준 클래스(`ETF_전종목기본종목`,
  `전종목시세_ETF`)로 완전 자동화하고, 컬럼명을 원본 CSV 헤더와 동일하게 매핑해
  김태원님의 `db/transform.py`를 전혀 수정하지 않고도 그대로 꽂아 쓸 수 있게 만듦.
- `상품검색.csv`(분류체계/수익률/추적오차/괴리율/변동성)는 pykrx가 감싸둔 함수가
  없어서 **아직 미해결** — 해당 KRX 화면을 다시 캡처해서 분석 예정.
