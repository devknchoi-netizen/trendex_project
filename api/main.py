"""
TrendX ETF Backend (FastAPI)
실행:  uvicorn api.main:app --reload --port 8000
문서:  http://127.0.0.1:8000/docs
"""
import os
from datetime import datetime

from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
from apscheduler.schedulers.background import BackgroundScheduler

from api.kis import get_access_token, get_jisu_price

load_dotenv()   # 프로젝트 루트/상위의 .env 자동 탐색 (KIS 키 등)

# 개발용 DB 계정(코드에 고정). docker-compose 의 environment / .env 값이 있으면 우선 적용됨.
DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_PORT = os.environ.get("DB_PORT", "3306")
DB_NAME = os.environ.get("DB_NAME", "etf")
DB_USER = os.environ.get("DB_USER", "admin")
DB_PASS = os.environ.get("DB_PASS", "devpass")

engine = create_engine(
    f"mysql+pymysql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4",
    pool_pre_ping=True,      # 커넥션 끊김 자동 감지
)

app = FastAPI(title="TrendX ETF API")

# 프론트(다른 포트/파일)에서 호출할 수 있게 CORS 허용 (개발용)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/ipo")
def new_listings(
    date: str = Query(None, description="상장일 YYYYMMDD (예: 20260728). 미지정 시 최근 상장일"),
    limit: int = Query(5, ge=0, description="화면 목록에 표시할 개수. count(그날 실제 상장 총수)와 무관"),
):
    """신규 상장 ETF. count=그날 실제 상장 총수, items=화면 표시용 상위 limit개.
       컬럼: 종목명·종가·대비·등락률·추적배수·운용사."""
    with engine.connect() as conn:
        ref_date = conn.execute(text("SELECT MAX(`등록일`) FROM etf")).scalar()   # 최신 데이터 기준일

        if date:                                    # 특정 상장일 지정
            try:
                listed = datetime.strptime(date, "%Y%m%d").strftime("%Y/%m/%d")
            except ValueError:
                raise HTTPException(status_code=400, detail="date는 YYYYMMDD 형식이어야 합니다 (예: 20260728)")
        else:                                       # 미지정 → 최신 스냅샷의 가장 최근 상장일
            listed = conn.execute(text(
                "SELECT MAX(`상장일`) FROM etf WHERE `등록일`=:rd"), {"rd": ref_date}).scalar()

        # ① 그날 실제 상장 총수 (화면 표시 개수와 무관) — 제목의 'N종목'
        total = conn.execute(text(
            "SELECT COUNT(*) FROM etf WHERE `상장일`=:listed AND `등록일`=:rd"),
            {"listed": listed, "rd": ref_date}).scalar()

        # ② 화면 표시용 상위 limit개만 (나머지는 + 버튼 → 상세화면에서)
        rows = conn.execute(text("""
            SELECT `종목명`, `종가`, `대비`, `등락률`, `추적배수`, `운용사`
            FROM etf
            WHERE `상장일` = :listed AND `등록일` = :rd
            ORDER BY CASE `추적배수`                     -- 추적배수 높은 순 (x2 > x1 > -1 > -2)
                       WHEN 'x2' THEN 2 WHEN 'x1' THEN 1
                       WHEN '-1' THEN -1 WHEN '-2' THEN -2 ELSE 0 END DESC
            LIMIT :limit
        """), {"listed": listed, "rd": ref_date, "limit": limit}).mappings().all()

    return {
        "reference_date": str(ref_date),   # 데이터 기준일(등록일) — 화면 '오늘 날짜'용
        "listed_date": listed,             # 신규상장 기준 상장일
        "count": total,                    # ★ 그날 실제 상장 총수 (표시 개수 아님)
        "shown": len(rows),                # 실제 화면에 뿌린 개수(참고)
        "items": [dict(r) for r in rows],
    }


# ============ 지수(국내) 시세 — KIS API ============
JISU_CODES = {"KOSPI": "0001", "KOSDAQ": "1001", "KOSPI200": "2001"}


@app.get("/api/jisu")
def jisu(code: str = Query("0001", description="지수코드 (KOSPI=0001, KOSDAQ=1001, KOSPI200=2001)")):
    """국내 지수 현재가 (KIS API). 화면이 열릴 때 이 API를 호출하면 됨."""
    token = get_access_token()               # 만료 전이면 캐시 재사용, 아니면 자동 발급
    data = get_jisu_price(token, code)
    if data.get("rt_cd") != "0":             # KIS 정상 응답 코드 '0'
        raise HTTPException(status_code=502, detail=f"KIS 오류: {data.get('msg1')}")

    o = data.get("output1") or data.get("output") or {}
    return {
        "code": code,
        "price":       o.get("bstp_nmix_prpr"),       # 지수 현재가
        "change":      o.get("bstp_nmix_prdy_vrss"),  # 전일대비
        "change_rate": o.get("bstp_nmix_prdy_ctrt"),  # 등락률(%)
        # ⚠️ 위 필드명은 실제 응답을 보고 조정하세요. 확인용으로 raw 도 같이 반환:
        "raw": o,
    }


# ============ 24시간마다 KIS 토큰 자동 재발급 ============
scheduler = BackgroundScheduler()


@app.on_event("startup")
def _startup():
    # 서버 켤 때 1회 발급 (첫 요청이 느려지지 않게 미리)
    try:
        get_access_token(force=True)
    except Exception as e:
        print("[KIS] 초기 토큰 발급 실패:", e)
    # 23시간마다 강제 재발급 (24h 만료 전에 미리 갱신)
    scheduler.add_job(lambda: get_access_token(force=True), "interval", hours=23, id="kis_token")
    scheduler.start()
    print("[스케줄러] 23시간마다 KIS 토큰 갱신 예약됨")


@app.on_event("shutdown")
def _shutdown():
    scheduler.shutdown(wait=False)
