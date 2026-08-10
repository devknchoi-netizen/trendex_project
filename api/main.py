"""
TrendX ETF Backend (FastAPI)
실행:  uvicorn api.main:app --reload --port 8000
문서:  http://127.0.0.1:8000/docs
"""
import os
from datetime import datetime

from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import bindparam, create_engine, text
from dotenv import load_dotenv

load_dotenv()   # 프로젝트 루트/상위의 .env 자동 탐색 (DB 계정 등)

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
            SELECT `종목명`, `종가`, `대비`, `등락률`, `추적배수`, `운용사`, `종목코드`
            FROM etf
            WHERE `상장일` = :listed AND `등록일` = :rd
            ORDER BY `등락률` DESC
            LIMIT :limit
        """), {"listed": listed, "rd": ref_date, "limit": limit}).mappings().all()

    return {
        "reference_date": str(ref_date),   # 데이터 기준일(등록일) — 화면 '오늘 날짜'용
        "listed_date": listed,             # 신규상장 기준 상장일
        "count": total,                    # ★ 그날 실제 상장 총수 (표시 개수 아님)
        "shown": len(rows),                # 실제 화면에 뿌린 개수(참고)
        "items": [dict(r) for r in rows],
    }


# ============ ETF 랭킹 TOP5 ============
_RANK_ORDER = {
    "updown": "`등락률` DESC",       # 등락률 순
    "volume": "`거래량` DESC",       # 거래량 순
    "nav":    "`순자산총액` DESC",   # 순자산총액 순
    # "flow"(자금유입)은 데이터 없어 미개발
}


@app.get("/api/ranking")
def ranking(
    by: str = Query("updown", description="정렬기준: updown(등락률)/volume(거래량)/nav(순자산총액)"),
    limit: int = Query(5, ge=1, le=100),
):
    """ETF 랭킹. 최신 스냅샷을 by 기준으로 정렬해 상위 limit개.
       표시 컬럼은 신규상장과 동일: 종목명·종가·대비·등락률·추적배수·운용사."""
    if by not in _RANK_ORDER:
        raise HTTPException(status_code=400, detail="by는 updown/volume/nav 중 하나여야 합니다")
    with engine.connect() as conn:
        ref_date = conn.execute(text("SELECT MAX(`등록일`) FROM etf")).scalar()
        rows = conn.execute(text(f"""
            SELECT `종목명`, `종가`, `대비`, `등락률`, `추적배수`, `운용사`, `종목코드`
            FROM etf
            WHERE `등록일` = :rd
            ORDER BY {_RANK_ORDER[by]}
            LIMIT :limit
        """), {"rd": ref_date, "limit": limit}).mappings().all()
    return {"by": by, "count": len(rows), "items": [dict(r) for r in rows]}


# ============ ETF 시장 트리맵 (테마별=업종 / 운용사별) ============
# "업종"은 KRX가 실제로 업종섹터로 태그해둔 것만 값이 있고(정보기술/헬스케어 등),
# 나머지(채권/전략/단일종목/혼합자산 등)는 전부 "기타"라 그대로 묶으면 트리맵이
# "기타" 한 덩어리로 뒤덮인다. 업종이 "기타"일 땐 대분류(주식/채권/원자재/통화/
# 혼합자산)로 대신 나눠서 최소한 자산군 단위로는 구분되게 한다.
_TM_GROUP = {
    "sector": "CASE WHEN `업종` = '기타' THEN `대분류` ELSE `업종` END",
    "manager": "`운용사`",
}


@app.get("/api/treemap")
def treemap(
    by: str = Query("sector", description="sector(테마별=업종) / manager(운용사별)"),
    asset: str = Query(None, description="대분류로 범위 제한 (예: 주식). 미지정 시 전체 자산군"),
):
    """그룹별 순자산총액(칸 크기) + 순자산 가중 등락률(색). 순자산총액 큰 순.
       asset을 주면 그 대분류로 필터링(예: explorer의 '주식' 탭 트리맵) —
       미지정이면 대시보드처럼 전체 자산군 대상."""
    if by not in _TM_GROUP:
        raise HTTPException(status_code=400, detail="by는 sector/manager 중 하나여야 합니다")
    col = _TM_GROUP[by]
    where = ["`등록일` = :rd", f"{col} IS NOT NULL"]
    params = {"rd": None}
    if asset:
        where.append("`대분류` = :asset")
        params["asset"] = asset
    with engine.connect() as conn:
        ref_date = conn.execute(text("SELECT MAX(`등록일`) FROM etf")).scalar()
        params["rd"] = ref_date
        rows = conn.execute(text(f"""
            SELECT {col} AS name,
                   SUM(`순자산총액`)                                        AS value,
                   ROUND(SUM(`순자산총액`*`등락률`)/NULLIF(SUM(`순자산총액`),0), 2) AS `change`
            FROM etf
            WHERE {" AND ".join(where)}
            GROUP BY {col}
            ORDER BY value DESC
        """), params).mappings().all()
    return {"by": by, "count": len(rows),
            "items": [{"name": r["name"], "value": int(r["value"]), "change": float(r["change"])} for r in rows]}


# ============ 주식 분류별 평균 등락률 (explorer) ============
# (컬럼, 추가필터, 정렬) — by 화이트리스트로만 접근
_STOCK_CLASS = {
    "region": ("`국가`",       "AND `대분류`='주식'",                "AVG(`등락률`) DESC"),
    "sector": ("`업종`",       "AND `대분류`='주식'",                "AVG(`등락률`) DESC"),
    "size":   ("`소분류`",     "AND `대분류`='주식' AND `중분류`='규모'", "FIELD(`소분류`,'대형주','중형주','소형주')"),
    "stock":  ("`기초지수명`",  "AND `대분류`='주식' AND `중분류`='단일종목'", "AVG(`등락률`) DESC"),
}


@app.get("/api/stock-class")
def stock_class(by: str = Query("region", description="region(국가)/sector(업종)/size(규모)/stock(단일종목)")):
    """주식 세부분류별 평균 등락률. 최신 스냅샷 기준."""
    if by not in _STOCK_CLASS:
        raise HTTPException(status_code=400, detail="by는 region/sector/size/stock 중 하나여야 합니다")
    col, extra, order = _STOCK_CLASS[by]
    with engine.connect() as conn:
        ref_date = conn.execute(text("SELECT MAX(`등록일`) FROM etf")).scalar()
        rows = conn.execute(text(f"""
            SELECT {col} AS name, ROUND(AVG(`등락률`), 3) AS `change`
            FROM etf
            WHERE `등록일` = :rd {extra} AND {col} IS NOT NULL AND {col} <> ''
            GROUP BY {col}
            ORDER BY {order}
        """), {"rd": ref_date}).mappings().all()
    return {"by": by, "count": len(rows),
            "items": [{"name": r["name"], "change": float(r["change"])} for r in rows]}


# ============ 세계지도용 — 국가별 평균 등락률 ============
@app.get("/api/region-returns")
def region_returns():
    """대시보드 세계지도용 국가별 평균 등락률. 화면이 국가명으로 값을 찾아 쓰도록
       {국가: 등락률} 딕셔너리로 반환한다. 최신 스냅샷(등록일) 기준."""
    with engine.connect() as conn:
        ref_date = conn.execute(text("SELECT MAX(`등록일`) FROM etf")).scalar()
        rows = conn.execute(text("""
            SELECT `국가` AS name, ROUND(AVG(`등락률`), 2) AS chg
            FROM etf
            WHERE `등록일` = :rd AND `국가` IS NOT NULL AND `국가` <> ''
            GROUP BY `국가`
        """), {"rd": ref_date}).mappings().all()
    return {r["name"]: float(r["chg"]) for r in rows}


# ============ 대분류의 (중분류·소분류)별 평균 등락률 — explorer 채권/원자재 등 ============
@app.get("/api/class-breakdown")
def class_breakdown(asset: str = Query(..., description="대분류 (예: 채권, 원자재)")):
    """주어진 대분류의 (중분류, 소분류)별 평균 등락률. 최신 스냅샷 기준."""
    with engine.connect() as conn:
        ref_date = conn.execute(text("SELECT MAX(`등록일`) FROM etf")).scalar()
        rows = conn.execute(text("""
            SELECT `중분류` AS mid, `소분류` AS sub, ROUND(AVG(`등락률`), 3) AS `change`
            FROM etf
            WHERE `대분류`=:asset AND `등록일`=:rd
              AND `중분류` IS NOT NULL AND `소분류` IS NOT NULL
            GROUP BY `중분류`, `소분류`
            ORDER BY `중분류`, `소분류`
        """), {"asset": asset, "rd": ref_date}).mappings().all()
    return {"asset": asset, "count": len(rows),
            "items": [{"mid": r["mid"], "sub": r["sub"], "change": float(r["change"])} for r in rows]}


# ============ 기타(대분류가 주식/채권/원자재/통화가 아닌 것 — 부동산 포함) 대분류별 평균 등락률 ============
@app.get("/api/etc-class")
def etc_class():
    """기타 = 대분류 NOT IN (주식,채권,원자재,통화). (부동산·혼합자산·기타 등 나머지 전부). 대분류별 평균 등락률."""
    with engine.connect() as conn:
        ref_date = conn.execute(text("SELECT MAX(`등록일`) FROM etf")).scalar()
        rows = conn.execute(text("""
            SELECT `대분류` AS name, ROUND(AVG(`등락률`), 3) AS `change`
            FROM etf
            WHERE `등록일`=:rd
              AND `대분류` NOT IN ('주식','채권','원자재','통화')
              AND `대분류` IS NOT NULL AND `대분류` <> ''
            GROUP BY `대분류`
            ORDER BY `change` DESC
        """), {"rd": ref_date}).mappings().all()
    return {"count": len(rows),
            "items": [{"name": r["name"], "change": float(r["change"])} for r in rows]}


# ============ 통화 중분류별 평균 등락률 ============
@app.get("/api/currency-class")
def currency_class():
    """대분류=통화 → 중분류별 평균 등락률. 최신 스냅샷 기준."""
    with engine.connect() as conn:
        ref_date = conn.execute(text("SELECT MAX(`등록일`) FROM etf")).scalar()
        rows = conn.execute(text("""
            SELECT `중분류` AS name, ROUND(AVG(`등락률`), 3) AS `change`
            FROM etf
            WHERE `대분류`='통화' AND `등록일`=:rd AND `중분류` IS NOT NULL AND `중분류` <> ''
            GROUP BY `중분류`
            ORDER BY `change` DESC
        """), {"rd": ref_date}).mappings().all()
    return {"count": len(rows),
            "items": [{"name": r["name"], "change": float(r["change"])} for r in rows]}


# ============ 전체 — 대분류별 평균 등락률 (explorer '전체' 탭) ============
@app.get("/api/overall-class")
def overall_class():
    """전체 = 대분류별 평균 등락률 (내림차순)."""
    with engine.connect() as conn:
        ref_date = conn.execute(text("SELECT MAX(`등록일`) FROM etf")).scalar()
        rows = conn.execute(text("""
            SELECT `대분류` AS name, ROUND(AVG(`등락률`), 3) AS `change`
            FROM etf
            WHERE `등록일`=:rd AND `대분류` IS NOT NULL AND `대분류` <> ''
            GROUP BY `대분류`
            ORDER BY `change` DESC
        """), {"rd": ref_date}).mappings().all()
    return {"count": len(rows),
            "items": [{"name": r["name"], "change": float(r["change"])} for r in rows]}


# ============ ETF 목록 필터 dropdown 옵션 ============
@app.get("/api/etf-filters")
def etf_filters():
    """ETF 목록 필터 옵션: 국가·추적배수·과세유형·운용사·등록일의 distinct 값."""
    with engine.connect() as conn:
        def distinct(col):   # col은 고정 리터럴만 전달 (주입 위험 없음)
            return [r[0] for r in conn.execute(text(
                f"SELECT DISTINCT `{col}` FROM etf WHERE `{col}` IS NOT NULL AND `{col}` <> '' ORDER BY `{col}`"
            )).all()]
        result = {
            "국가":     distinct("국가"),
            "추적배수":  distinct("추적배수"),
            "과세유형":  distinct("과세유형"),
            "운용사":    distinct("운용사"),
            "등록일":    [str(r[0])[:10] for r in conn.execute(text(
                "SELECT DISTINCT `등록일` FROM etf WHERE `등록일` IS NOT NULL ORDER BY `등록일` DESC"
            )).all()],
        }
    return result


# ============ ETF 목록 조회 (분류 클릭 + 드롭다운 필터 + 페이징) ============
_CLS_COL = {                              # 분류 클릭 type → (컬럼, 추가조건)
    "region": ("`국가`",       ""),
    "sector": ("`업종`",       ""),
    "size":   ("`소분류`",     " AND `중분류`='규모'"),
    "stock":  ("`기초지수명`",  " AND `중분류`='단일종목'"),
    "daebun": ("`대분류`",     ""),   # '전체' 탭에서 대분류 막대 클릭
    "jung":   ("`중분류`",     ""),   # 통화 등 중분류 막대 클릭
}
_SORT_COLS = {"등락률", "종가", "거래량", "순자산총액", "대비"}


@app.get("/api/etfs")
def etfs(
    asset: str = Query(None, description="자산군 탭(대분류). '기타'=주식/채권/원자재/통화 제외"),
    cls_type: str = Query(None, description="분류 클릭 종류: region/sector/size/stock"),
    cls_key: str = Query(None, description="분류 클릭 값 (예: 미국, 반도체)"),
    country: str = Query(None), leverage: str = Query(None),
    tax: str = Query(None), mgr: str = Query(None),
    date: str = Query(None, description="조회일자(등록일) YYYY-MM-DD. 미지정 시 최신"),
    sort_by: str = Query("등락률"), ascending: bool = Query(False),
    limit: int = Query(10, ge=1, le=200), offset: int = Query(0, ge=0),
):
    """참고 filter_and_sort_etfs 로직 이식: 전체(=None)면 통과, 지정하면 AND 필터. 정렬은 sort_by DESC(기본)."""
    where, params = ["1=1"], {}
    with engine.connect() as conn:
        if not date:
            date = str(conn.execute(text("SELECT MAX(`등록일`) FROM etf")).scalar())[:10]
        where.append("DATE(`등록일`)=:date"); params["date"] = date

        if asset == "기타":
            where.append("`대분류` NOT IN ('주식','채권','원자재','통화')")
        elif asset:
            where.append("`대분류`=:asset"); params["asset"] = asset

        if cls_type == "midsub" and cls_key and "|" in cls_key:   # 채권/원자재: 중분류|소분류
            m, s = cls_key.split("|", 1)
            where.append("`중분류`=:_mid AND `소분류`=:_sub"); params["_mid"] = m; params["_sub"] = s
        elif cls_type in _CLS_COL and cls_key:               # 분류 클릭 (기본 필터)
            col, extra = _CLS_COL[cls_type]
            where.append(f"{col}=:cls_key{extra}"); params["cls_key"] = cls_key

        if country:  where.append("`국가`=:country");    params["country"]  = country
        if leverage: where.append("`추적배수`=:leverage"); params["leverage"] = leverage
        if tax:      where.append("`과세유형`=:tax");     params["tax"]      = tax
        if mgr:      where.append("`운용사`=:mgr");       params["mgr"]      = mgr

        wc = " AND ".join(where)
        sc = f"`{sort_by}`" if sort_by in _SORT_COLS else "`등락률`"   # 정렬 컬럼 화이트리스트
        dr = "ASC" if ascending else "DESC"
        total = conn.execute(text(f"SELECT COUNT(*) FROM etf WHERE {wc}"), params).scalar()
        rows = conn.execute(text(f"""
            SELECT `종목명`, `종가`, `대비`, `등락률`, `추적배수`, `운용사`, `종목코드`
            FROM etf WHERE {wc}
            ORDER BY {sc} {dr}, `종목명`
            LIMIT :limit OFFSET :offset
        """), {**params, "limit": limit, "offset": offset}).mappings().all()
    return {"date": date, "total": int(total), "count": len(rows), "items": [dict(r) for r in rows]}


# ============ ETF 상세 페이지 "기본 정보" (1건) ============
@app.get("/api/etf-detail")
def etf_detail(code: str = Query(..., description="종목코드")):
    """ETF 상세용 기본정보 1건. 최신 스냅샷 기준."""
    with engine.connect() as conn:
        ref_date = conn.execute(text("SELECT MAX(`등록일`) FROM etf")).scalar()
        row = conn.execute(text("""
            SELECT `종목명`, `순자산가치(NAV)` AS nav, `과세유형` AS tax, `변동성` AS volatility,
                   `총보수` AS fee, `추적오차` AS tracking_error, `괴리율` AS disparity,
                   `국가` AS country, `업종` AS sector,
                   `기초시장분류` AS underlying_market, `기초지수명` AS index_name
            FROM etf WHERE `종목코드`=:code AND `등록일`=:rd
        """), {"code": code, "rd": ref_date}).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="종목을 찾을 수 없습니다")
    return dict(row)


# ============ 구성종목 중 "그 자체로 ETF인 것" 판별 (fund-of-funds 클릭 이동용) ============
@app.get("/api/etf-codes-check")
def etf_codes_check(codes: str = Query(..., description="쉼표로 구분된 종목코드 목록")):
    """주어진 종목코드들 중 우리 etf 테이블(최신 스냅샷)에 실제 존재하는 것만 반환.
       예: KODEX200 구성종목 중 개별 기업 대신 다른 ETF를 담고 있는 fund-of-funds
       경우, 그 구성종목을 클릭해 해당 ETF 상세로 이동할 수 있는지 프론트가 판별하는 용도."""
    code_list = [c.strip() for c in codes.split(",") if c.strip()][:200]
    if not code_list:
        return {"codes": []}
    with engine.connect() as conn:
        ref_date = conn.execute(text("SELECT MAX(`등록일`) FROM etf")).scalar()
        rows = conn.execute(text("""
            SELECT DISTINCT `종목코드` FROM etf
            WHERE `등록일`=:rd AND `종목코드` IN :codes
        """).bindparams(bindparam("codes", expanding=True)), {"rd": ref_date, "codes": code_list}).all()
    return {"codes": [r[0] for r in rows]}


