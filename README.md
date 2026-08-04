# trendex-dashboard

ETF/지수 트렌드 시각화 및 AI 기반 시장 요약 대시보드 (DevOps 인프라 프로젝트)

`db(MySQL)` · `api(FastAPI/WAS)` · `web(nginx)` 3개 컨테이너로 구성됩니다.

---

## 사전 준비

- **Docker Desktop** (실행 중이어야 함)
- **Python 3.12** (데이터 적재 스크립트를 호스트에서 실행)

> 개발용 DB 계정은 코드(`docker-compose.yml`)에 고정돼 있어 별도 `.env` 세팅이 필요 없습니다.

---

## 실행 방법

```bash
# 1) 데이터 적재 스크립트용 패키지 설치 (호스트에서 실행)
pip install -r requirements.txt

# 2) 컨테이너 3개(db·api·web) 빌드 & 실행
docker compose up -d --build
docker compose ps          # 3개 모두 running, db 는 healthy 여야 정상

# 3) 데이터 적재 (data/<날짜> 폴더 중 DB에 아직 없는 날짜만 자동 적재)
python db/load_etf.py
```

### 3) 적재 스크립트 설명
`db/load_etf.py` 는 **날짜를 인자로 받지 않습니다.**
- `data/` 아래 `YYYYMMDD` 형식 폴더들을 훑고,
- DB의 `etf.등록일` 에 **아직 없는 날짜 폴더만 골라** 병합·가공해 적재합니다.
- 이미 있는 날짜는 건너뜁니다. (새 날짜 폴더를 추가한 뒤 다시 실행하면 그 날짜만 채워짐)

---

## 접속 주소

| 대상 | 주소 |
|---|---|
| **대시보드 (화면)** | http://localhost:8080 |
| API 문서 (Swagger) | http://localhost:8000/docs |

> ⚠️ 코드/화면을 고친 뒤 화면이 안 바뀌면 **브라우저 강력 새로고침**: `Cmd + Shift + R`
> (예전 캐시가 남아 있을 수 있어, 처음 접속 시에도 한 번 해주면 확실합니다)

---

## DB 직접 접속 (DBeaver 등)

| 항목 | 값 |
|---|---|
| Host | **127.0.0.1** (← `localhost` 아님) |
| Port | 3306 |
| Database | etf |
| User / Password | admin / devpass |

- `localhost` 로 하면 IPv6(`::1`)로 붙어 실패할 수 있어 **`127.0.0.1`** 을 권장합니다.
- MySQL 8 접속 옵션: `allowPublicKeyRetrieval=TRUE`, `useSSL=false`
- 확인: `SELECT * FROM etf LIMIT 5;`

---

## 코드 수정 반영

| 수정 대상 | 필요한 조치 |
|---|---|
| 프론트(`front/*.html`) | **브라우저 새로고침** (`Cmd+Shift+R`) — 볼륨 마운트라 즉시 반영 |
| api 파이썬 코드(`api/*.py`) | 자동 `--reload` → **브라우저 새로고침**만 |
| `requirements.txt` / `Dockerfile` / `docker-compose.yml` | `docker compose up -d --build` |

---

## (선택) 지수 시세 기능 — KIS OpenAPI 키

`/api/jisu`(국내 지수 시세)는 한국투자증권 OpenAPI 키가 필요합니다. **없어도 나머지 기능(신규상장 등)은 정상 동작**합니다.

사용하려면 프로젝트 루트에 `.env` 를 만들고:

```env
APP_KEY_REAL=발급받은_APP_KEY
APP_SECRET_REAL=발급받은_APP_SECRET
```

`.env` 는 git에 올라가지 않습니다(`.gitignore` 등록됨).

---

## 종료 / 정리

```bash
docker compose down          # 컨테이너 정리 (DB 데이터=볼륨은 유지)
docker compose down -v       # 볼륨까지 삭제 (DB 데이터 완전 초기화)
```
