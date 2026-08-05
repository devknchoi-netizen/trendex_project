# TrendX — 구현 내용 (Architecture)

ETF/지수 트렌드 시각화 대시보드. **DB(MySQL) · WAS(FastAPI) · Web(nginx)** 3계층을 Docker로 구성하고, ETF 데이터를 가공·적재해 화면에 시각화한다.

---

## 1. 전체 아키텍처

```
                        ┌───────────────── Docker network (compose 자동생성) ─────────────────┐
  브라우저                │                                                                     │
  localhost:8080  ──────▶│  etf-web (nginx:80)                                                  │
                        │     ├─ /            → 정적 파일(front/*.html) 서빙                    │
                        │     └─ /api/*  ──프록시──▶  etf-api (FastAPI/uvicorn:8000)            │
                        │                                   │                                   │
                        │                                   ├─ SQLAlchemy ──▶ etf-db (MySQL:3306)│
                        │                                   └─ requests   ──▶ 한국투자증권 OpenAPI │
  (호스트)               │                                                        (지수 시세)      │
  python db/load_etf.py ─────────(적재)──────────────────────────────────────▶ etf-db           │
                        └─────────────────────────────────────────────────────────────────────┘
```

- **Web**: 화면(HTML/JS)을 서빙하고 `/api/*`를 WAS로 프록시
- **WAS**: DB 조회 + 외부(KIS) 시세 API를 묶어 JSON으로 응답
- **DB**: 가공된 ETF 스냅샷 저장 (날짜별 누적)
- **데이터 적재**: 호스트에서 `db/load_etf.py`로 CSV → 가공 → DB 적재

---

## 2. 인프라 (Docker)

### `docker-compose.yml` — 3개 서비스

| 서비스 | 컨테이너 | 이미지/빌드 | 포트 | 역할 |
|---|---|---|---|---|
| `db` | etf-db | `mysql:8.0` | 3306:3306 | MySQL. utf8mb4, healthcheck, `mysqldata` 볼륨 |
| `api` | etf-api | `api/Dockerfile` | 8000:8000 | FastAPI. `--reload`, `./api` 볼륨 마운트 |
| `web` | etf-web | `web/Dockerfile` | 8080:80 | nginx. `./front`·`nginx.conf` 볼륨 마운트 |

**핵심 설정**
- **DB 계정은 코드에 고정**(개발용): `etf / admin / devpass`, root `rootpass` → `.env` 없이 `docker compose up` 가능
- `api`의 `env_file: .env (required:false)` → KIS 키(`APP_KEY_REAL` 등)는 있으면 사용, 없으면 지수 기능만 비활성
- 컨테이너 간 통신은 **컨테이너 이름**으로: `DB_HOST=db`, nginx `proxy_pass http://api:8000`
- `mysqldata` 볼륨 → 컨테이너를 지워도 **DB 데이터 유지**
- `depends_on` + healthcheck → **db가 healthy가 된 뒤 api 기동**
- 코드 볼륨 마운트 → **파이썬/HTML 수정 시 재빌드 없이 반영**(브라우저 새로고침만)

### `api/Dockerfile` — WAS 이미지
```
FROM python:3.12-slim → api/requirements.txt 설치 → api/ 복사 → uvicorn 실행
```

### `web/Dockerfile` — Web 이미지
```
FROM nginx:alpine → front/ 를 웹루트로 복사 → nginx.conf 적용
```

---

## 3. Web 서버 (`web/nginx.conf`)

| 지시어 | 역할 |
|---|---|
| `listen 80` | 컨테이너 내부 80 대기 (호스트 8080 매핑) |
| `root /usr/share/nginx/html` + `index etf_dashboard.html` | 정적 파일 루트, 기본 페이지 |
| `location / { try_files ... }` | 정적 HTML/JS 서빙 |
| `location /api/ { proxy_pass http://api:8000; }` | **`/api/*` 요청을 WAS로 프록시** |

→ 프론트는 상대경로 `fetch('/api/...')`만 호출하면 nginx가 WAS로 넘겨준다. (CORS 불필요, 도메인 바뀌어도 코드 그대로)

---

## 4. 데이터 파이프라인 (`db/`)

원본 CSV(`data/<YYYYMMDD>/`)를 하나의 ETF 테이블로 가공·적재한다.

### `db/transform.py` — `build_etf(date)`
날짜 폴더의 원본 3파일을 병합·가공해 DataFrame 반환.

1. **읽기(euc-kr)**: `basic_{date}.csv`, `sise_{date}.csv`(순자산총액 제외), `상품검색.csv`
2. **병합**: `종목코드·종목명` 기준 inner join (상품검색 + 시세 + basic)
3. **가공**:
   - `분류체계` → **`대분류/중분류/소분류`** 로 분리 (`-` split)
   - `추적배수` 코드화: 일반→`x1`, 2X 레버리지→`x2`, 1X 인버스→`-1`, 2X 인버스→`-2`
   - **국가/업종**(데모용 임의값, seed=42 고정) 부여
   - **`등록일`** = 폴더 날짜 (스냅샷 구분 키)

### `db/load_etf.py` — 증분 적재
- `existing_dates()`: DB `etf.등록일`에 **이미 있는 날짜** 조회 (테이블 없으면 첫 실행으로 간주)
- `date_folders()`: `data/` 아래 `YYYYMMDD` 폴더 목록
- `main()`: **DB에 없는 날짜만** 골라 `build_etf()` → `to_sql(append)`
- DB 계정은 코드 고정값(+`.env` 우선), `mysql+pymysql` 엔진 사용
- 실행: `python db/load_etf.py` (날짜 인자 불필요 — 빈 날짜만 자동 채움)

> `등록일` 컬럼으로 **날짜별 스냅샷을 누적**하고, API는 항상 `MAX(등록일)`(최신 스냅샷)을 기준으로 조회한다.

---

## 5. API (`api/`)

### `api/main.py` — FastAPI 앱
- SQLAlchemy 엔진(`mysql+pymysql`, `pool_pre_ping`), CORS 허용(개발용)
- APScheduler로 **KIS 토큰 23시간마다 자동 재발급**

**엔드포인트 목록**

| 메서드·경로 | 설명 | 주요 파라미터 |
|---|---|---|
| `GET /health` | 헬스체크 | — |
| `GET /api/ipo` | **신규상장** 종목. `count`=그날 실제 상장 총수, `items`=상위 limit개 (추적배수 높은 순) | `date`, `limit` |
| `GET /api/ranking` | **ETF 랭킹 TOP5** (등락률/거래량/순자산총액 정렬) | `by=updown\|volume\|nav` |
| `GET /api/treemap` | **시장 트리맵** — 칸 크기=순자산총액 합, 색=순자산 가중 등락률 | `by=sector\|manager` |
| `GET /api/stock-class` | **주식 세부분류별** 평균 등락률 | `by=region\|sector\|size\|stock` |
| `GET /api/class-breakdown` | 대분류의 **(중분류·소분류)별** 평균 등락률 (채권·원자재) | `asset` |
| `GET /api/etc-class` | **기타**(주식/채권/원자재/통화 제외) 대분류별 평균 등락률 | — |
| `GET /api/currency-class` | **통화** 중분류별 평균 등락률 | — |
| `GET /api/etf-filters` | ETF 목록 **필터 dropdown** distinct 값(국가·추적배수·과세유형·운용사·등록일) | — |
| `GET /api/etfs` | **ETF 목록 조회** — 분류 클릭 + 드롭다운 필터 + 페이징 | `asset, cls_type, cls_key, country, leverage, tax, mgr, date, limit, offset` |
| `GET /api/jisu` | **국내 지수 시세** (KIS OpenAPI) | `code`(KOSPI=0001 …) |

**설계 포인트**
- 그룹 집계는 대부분 `MAX(등록일)` 최신 스냅샷 기준 `GROUP BY … AVG(등락률)`
- `/api/etfs`는 참고 `filter_and_sort_etfs` 로직 이식: **전체(=미지정)면 통과, 지정하면 AND 필터** + 자산군(대분류) 스코프 + `limit/offset` 페이징 + `total` 반환
- 동적 SQL의 컬럼/정렬은 **화이트리스트 dict**로만 접근(주입 방지), 값은 바인드 파라미터

### `api/kis.py` — 한국투자증권(KIS) 클라이언트
- `get_access_token(force)`: OAuth 토큰 **메모리 캐시**(만료 60초 여유), 만료 시 재발급 (`/oauth2/tokenP`)
- `get_jisu_price(token, code)`: 국내지수 시세 (`tr_id=FHPUP02110200`)
- 토큰은 파일 저장 없이 메모리에만 → *EKS 다중 파드 전환 시 이 캐시만 Redis로 교체*

---

## 6. 프론트엔드 (`front/`)

브라우저 단독 실행 가능한 HTML(인라인 CSS/JS). 차트는 인라인 SVG + **Plotly.js**(explorer) 사용.

| 파일 | 화면 | DB 연동 |
|---|---|---|
| `etf_dashboard.html` | **메인 대시보드** — 지수 카드(클릭 시 차트 전환), 세계지도/채권 토글, 투자자별 매매동향, ETF 랭킹 TOP5, 신규상장, 시장 트리맵 | `/api/ipo`, `/api/ranking`, `/api/treemap` |
| `etf_explorer.html` | **ETF 탐색** — 자산군 탭(주식/채권/원자재/통화/기타) → 분류(지역·업종·규모·단일종목) → 필터 목록 | `/api/stock-class`, `/api/class-breakdown`, `/api/etc-class`, `/api/currency-class`, `/api/etf-filters`, `/api/etfs` |
| `etf_detail.html` | **종목 상세** — 캔들+이동평균+거래량 차트, 순자금유입/괴리율, 기본정보, 구성종목(정렬 콤보) | (프로토타입: 이름 기반 목업) |

**연동 방식**
- 목록/랭킹/신규상장/트리맵 행 클릭 → `etf_detail.html?name=종목명` 이동
- explorer: **분류 클릭 + 드롭다운 + 조회일자**를 쿼리스트링으로 조합해 `/api/etfs` 서버 조회, "더보기"로 `offset` 페이징
- API 실패(예: `file://` 직접 열기) 시 **정적 폴백 데이터**로 화면 유지

---

## 7. 라이브러리 (`requirements.txt`)

의존성은 용도별로 2개로 분리:

- **`api/requirements.txt`** (컨테이너/WAS 최소 의존성)
  `fastapi`, `uvicorn[standard]`, `sqlalchemy`, `pymysql`, `python-dotenv`, `apscheduler`, `requests`

- **`requirements.txt`** (호스트: 데이터 적재·분석)
  위 + `pandas`, `numpy`, `openpyxl`(엑셀), `plotly`(차트), `finance-datareader`, `beautifulsoup4`/`selenium`/`playwright`(수집) 등

> 핵심 실행 경로에서 실제 사용하는 것은 **FastAPI·uvicorn·SQLAlchemy·pymysql·pandas·numpy·requests·apscheduler·python-dotenv** 이다.

---

## 8. 실행 요약

```bash
# 1) 인프라 기동 (db + api + web)
docker compose up -d --build
docker compose ps                 # 3개 running, db healthy 확인

# 2) 데이터 적재 (DB에 없는 날짜만 자동)
pip install -r requirements.txt
python db/load_etf.py

# 3) 접속
#   대시보드   http://localhost:8080
#   탐색       http://localhost:8080/etf_explorer.html
#   API 문서   http://localhost:8000/docs
```

**데이터 흐름 한 줄 요약**
`data/<날짜>/*.csv` → `transform.build_etf` → `load_etf`(증분 적재) → MySQL `etf` → FastAPI(`/api/*`) → nginx 프록시 → 브라우저 화면
