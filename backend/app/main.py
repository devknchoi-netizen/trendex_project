import datetime
import logging

from apscheduler.schedulers.background import BackgroundScheduler
from cachetools import TTLCache, cached
from fastapi import FastAPI, HTTPException, Response, status
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from app.bedrock import generate_market_summary
from app.config import settings
from app.db import load_today, save_points
from app.kis_client import (
    get_etf_stocks,
    get_etf_trend,
    get_index_price,
    get_investor_trend,
    get_overseas_index_price,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("trendex")

app = FastAPI(title="TrendeX API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

Instrumentator().instrument(app).expose(app)

# 국내 지수 (domestic-stock)
DOMESTIC_INDEX_CODES = {"KOSPI": "0001", "KOSDAQ": "1001", "KOSPI200": "2001"}
# 해외 지수 (overseas-price) — KIS 종목코드
OVERSEAS_INDEX_CODES = {
    "DOW": ".DJI",
    "NASDAQ": "COMP",
    "SP500": "SPX",
    "SOX": "SOX",       # 필라델피아반도체
    "SHANGHAI": "SHANG",  # 중국상해종합
}
INDEX_CODES = {**DOMESTIC_INDEX_CODES, **OVERSEAS_INDEX_CODES}

_summary_state = {"text": None, "generated_at": None}

# 지수는 요청마다 KIS를 직접 부르지 않고, 스케줄러가 주기적으로 미리 받아온 값을
# 메모리에 캐시해뒀다가 그대로 내려준다. 요청 시점에 KIS가 502를 주더라도 이전
# 스냅샷을 계속 서빙하므로 대시보드가 KIS 장애에 흔들리지 않는다.
_index_snapshot: dict[str, dict] = {}

# 해외 지수는 KIS가 분봉을 안 주고 최근 며칠치 일봉만 준다(inquire-daily-chartprice
# output2). 그래서 국내처럼 당일 분봉을 못 그리고, 대신 이 실제 일봉을 스냅샷과
# 같이 캐시해뒀다가 차트에 "가짜 09~15시 랜덤워크" 대신 실제 최근 종가 추이로 보여준다.
_overseas_series_snapshot: dict[str, list[dict]] = {}


def _fetch_index_price_live(name: str) -> dict:
    if name in DOMESTIC_INDEX_CODES:
        return get_index_price(DOMESTIC_INDEX_CODES[name])
    return get_overseas_index_price(OVERSEAS_INDEX_CODES[name])


def _extract_overseas_series(data: dict) -> list[dict]:
    bars = data.get("output2") or []
    points = [
        {"time": f"{b['stck_bsop_date'][4:6]}/{b['stck_bsop_date'][6:8]}", "price": float(b["ovrs_nmix_prpr"])}
        for b in bars
        if b.get("stck_bsop_date") and b.get("ovrs_nmix_prpr")
    ]
    points.reverse()  # KIS는 최신순으로 주므로 날짜순(과거->현재)으로 뒤집는다
    return points


def _extract_price_fields(name: str, data: dict) -> dict:
    if name in DOMESTIC_INDEX_CODES:
        output = data.get("output1") or data.get("output") or {}
        if isinstance(output, list):
            output = output[0] if output else {}
        return {
            "price": output.get("bstp_nmix_prpr"),
            "change": output.get("bstp_nmix_prdy_vrss"),
            "change_rate": output.get("bstp_nmix_prdy_ctrt"),
        }
    output = data.get("output1") or {}
    return {
        "price": output.get("ovrs_nmix_prpr"),
        "change": output.get("ovrs_nmix_prdy_vrss"),
        "change_rate": output.get("prdy_ctrt"),
    }


def _refresh_index_snapshot():
    for name in INDEX_CODES:
        try:
            data = _fetch_index_price_live(name)
            snap = _extract_price_fields(name, data)
            _index_snapshot[name] = snap
            if name not in DOMESTIC_INDEX_CODES:
                _overseas_series_snapshot[name] = _extract_overseas_series(data)
                # 해외지수는 KIS가 분봉을 안 줘서, 이 2분 주기 스냅샷 자체를 오늘자
                # 포인트로 조금씩 쌓아 당일 장중 흐름을 만든다 (국내 index_history와
                # 같은 테이블/스키마 재사용 — time은 KST HH:MM).
                if snap.get("price") is not None:
                    now_kst = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)
                    save_points(name, [{"time": now_kst.strftime("%H:%M"), "price": float(snap["price"])}])
        except Exception:
            logger.exception("지수 스냅샷 갱신 실패(%s) — 이전 값 유지", name)


@app.get("/health/live")
def health_live():
    # 프로세스 생존만 확인한다. 외부 API(KIS/Bedrock) 상태는 절대 검사하지 않는다.
    return {"status": "ok"}


@app.get("/health/ready")
def health_ready(response: Response):
    if not settings.kis_app_key or not settings.kis_app_secret:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready", "reason": "KIS credentials missing"}
    return {"status": "ready"}


@app.get("/api/v1/index")
def index_price(code: str = "KOSPI", *, response: Response):
    if code not in INDEX_CODES:
        raise HTTPException(status_code=400, detail=f"code는 {list(INDEX_CODES)} 중 하나여야 합니다")

    snap = _index_snapshot.get(code)
    if snap is None:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready", "reason": "지수 스냅샷을 아직 준비 중입니다"}

    return {"code": code, **snap}


_investor_cache = TTLCache(maxsize=8, ttl=settings.price_cache_ttl)


@cached(_investor_cache)
def _fetch_investor(market: str, upjong: str) -> dict:
    return get_investor_trend(market, upjong)


@app.get("/api/v1/investor")
def investor_trend(market: str = "ETF", upjong: str = "T000"):
    """투자자별 매매동향(거래대금). 기관/외국인/개인 × 매도/매수/순매수 → {items:[...]}."""
    try:
        data = _fetch_investor(market, upjong)
    except Exception as exc:
        logger.warning("투자자 매매동향 조회 실패: %s", exc)
        raise HTTPException(status_code=502, detail="투자자 매매동향 조회 실패") from exc

    o = (data.get("output") or [{}])[0]
    codes = {"기관": "orgn", "외국인": "frgn", "개인": "prsn"}

    def to_int(v):
        return int(v) if v not in (None, "") else 0

    return {"items": [
        {"투자자": kor,
         "매도": to_int(o.get(f"{c}_seln_tr_pbmn")),
         "매수": to_int(o.get(f"{c}_shnu_tr_pbmn")),
         "순매수": to_int(o.get(f"{c}_ntby_tr_pbmn"))}
        for kor, c in codes.items()
    ]}


_trend_cache = TTLCache(maxsize=8, ttl=settings.price_cache_ttl)


@cached(_trend_cache)
def _fetch_etf_trend(code: str, period: str) -> dict:
    return get_etf_trend(code, period)


@app.get("/api/v1/etf-trend")
def etf_trend(period: str = "D", code: str = "069500"):
    """ETF 기간별 시세(일/주/월/년봉). price=현재가 요약(output1), bars=봉 배열(과거→현재, output2)."""
    if period not in ("D", "W", "M", "Y"):
        raise HTTPException(status_code=400, detail="period는 D/W/M/Y 중 하나여야 합니다")
    try:
        data = _fetch_etf_trend(code, period)
    except Exception as exc:
        logger.warning("ETF 기간시세 조회 실패(%s/%s): %s", code, period, exc)
        raise HTTPException(status_code=502, detail="ETF 기간시세 조회 실패") from exc

    o1 = data.get("output1") or {}
    price = {
        "종목코드": o1.get("stck_shrn_iscd"),
        "종목명": o1.get("hts_kor_isnm"),
        "현재가": o1.get("stck_prpr"),
        "전일대비부호": o1.get("prdy_vrss_sign"),
        "전일대비": o1.get("prdy_vrss"),
        "등락률": o1.get("prdy_ctrt"),
        "거래량": o1.get("acml_vol"),
    }

    def _f(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return 0.0

    bars = [
        {"date": b.get("stck_bsop_date"),
         "o": _f(b.get("stck_oprc")), "h": _f(b.get("stck_hgpr")),
         "l": _f(b.get("stck_lwpr")), "c": _f(b.get("stck_clpr")),
         "v": int(_f(b.get("acml_vol")))}
        for b in reversed(data.get("output2") or [])
        if b.get("stck_bsop_date")
    ]
    return {"price": price, "bars": bars}


_stocks_cache = TTLCache(maxsize=32, ttl=settings.price_cache_ttl)


@cached(_stocks_cache)
def _fetch_etf_stocks(code: str) -> dict:
    return get_etf_stocks(code)


@app.get("/api/v1/etf-stocks")
def etf_stocks(code: str = "069500"):
    """ETF 구성종목(PDF). items=[{종목코드,종목명,현재가,전일대비,전일대비부호,등락률,거래량,비중}]."""
    try:
        data = _fetch_etf_stocks(code)
    except Exception as exc:
        logger.warning("ETF 구성종목 조회 실패(%s): %s", code, exc)
        raise HTTPException(status_code=502, detail="ETF 구성종목 조회 실패") from exc

    def _f(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return 0.0

    items = [
        {"종목코드": s.get("stck_shrn_iscd"),
         "종목명": s.get("hts_kor_isnm"),
         "현재가": _f(s.get("stck_prpr")),
         "전일대비": _f(s.get("prdy_vrss")),
         "전일대비부호": s.get("prdy_vrss_sign"),
         "등락률": _f(s.get("prdy_ctrt")),
         "거래량": int(_f(s.get("acml_vol"))),
         "비중": _f(s.get("etf_cnfg_issu_rlim"))}
        for s in (data.get("output2") or [])
        if s.get("stck_shrn_iscd")
    ]
    return {"items": items}


def _parse_intraday_points(data: dict) -> list[dict]:
    bars = data.get("output") or []
    points = [
        {"time": f"{b['bsop_hour'][:2]}:{b['bsop_hour'][2:4]}", "price": float(b["bstp_nmix_prpr"])}
        for b in bars
        if b["bsop_hour"].isdigit() and int(b["bsop_hour"]) < 240000   # 999999·888888 마커행 제외
    ]
    points.reverse()  # KIS는 최신순으로 주므로 시간순(과거->현재)으로 뒤집는다
    return points


def _poll_intraday_history():
    """국내 지수 분봉을 SQLite에 조금씩 쌓는다. KIS가 한 번에 최근 100분치만
       주기 때문에, 몇 분마다 새로 온 시각만 추가해서 하루 전체 시계열을 만든다."""
    for code in DOMESTIC_INDEX_CODES:
        try:
            data = get_index_price(DOMESTIC_INDEX_CODES[code])  # 캐시 우회 — 매번 최신 호출
            save_points(code, _parse_intraday_points(data))
        except Exception:
            logger.exception("분봉 적재 실패(%s)", code)


@app.get("/api/v1/index/series")
def index_series(code: str = "KOSPI", *, response: Response):
    """지수 시계열. 국내는 당일 분봉(SQLite에 쌓인 오늘치, 없으면 KIS 최근 100분
       호출로 즉석 시딩). 해외는 KIS가 분봉을 안 줘서, 2분 주기 스냅샷을 오늘자로
       쌓아온 게 있으면 그걸(장중 흐름) 쓰고, 없으면(막 기동 직후 등) 최근 며칠치
       일봉(스냅샷 캐시)으로 대체한다."""
    if code not in INDEX_CODES:
        raise HTTPException(status_code=400, detail=f"code는 {list(INDEX_CODES)} 중 하나여야 합니다")

    if code not in DOMESTIC_INDEX_CODES:
        points = load_today(code) or _overseas_series_snapshot.get(code)
        if not points:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "not_ready", "reason": "지수 시계열을 아직 준비 중입니다"}
        return {"code": code, "points": points}

    points = load_today(code)
    if points:
        return {"code": code, "points": points}

    try:
        data = _fetch_index_price_live(code)
    except Exception as exc:
        logger.warning("KIS 조회 실패(%s): %s", code, exc)
        raise HTTPException(status_code=502, detail="KIS API 조회 실패") from exc

    points = _parse_intraday_points(data)
    save_points(code, points)
    return {"code": code, "points": points}


@app.get("/api/v1/summary/latest")
def summary_latest(response: Response):
    if not _summary_state["text"]:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready", "reason": "아직 배치가 요약을 생성하지 않았습니다"}
    response.headers["Cache-Control"] = f"public, max-age={settings.summary_cache_ttl}"
    return {"summary_text": _summary_state["text"], "generated_at": _summary_state["generated_at"]}


@app.post("/internal/summary/run")
def trigger_summary_batch():
    """배치를 즉시 1회 실행. 로컬 테스트 및 운영에서 CronJob 대신 수동 트리거용."""
    _run_summary_batch()
    if not _summary_state["text"]:
        raise HTTPException(status_code=502, detail="배치 실행 실패 (로그 확인)")
    return {"status": "ok", "generated_at": _summary_state["generated_at"]}


def _run_summary_batch():
    """지수 시세를 모아 Bedrock으로 시장 요약을 생성해 메모리에 캐시한다.
       요청 시점이 아니라 스케줄러가 주기적으로(1일 1회) 미리 실행한다."""
    snapshots = dict(_index_snapshot)
    if not snapshots:
        # 기동 직후 지수 스냅샷이 아직 하나도 안 채워졌으면(순서상 먼저 실행돼야
        # 하지만 KIS 응답이 느릴 수 있음) 빈 데이터로 Bedrock을 부르지 않고 다음
        # 주기(또는 index_snapshot 갱신 후 수동 트리거)를 기다린다.
        logger.warning("시장 요약 배치 스킵 — 지수 스냅샷이 아직 비어있음")
        return
    try:
        _summary_state["text"] = generate_market_summary(snapshots)
        _summary_state["generated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        logger.info("시장 요약 배치 완료")
    except Exception:
        logger.exception("시장 요약 배치 실패")


def _initial_snapshot_then_summary():
    """기동 직후 1회: 스냅샷을 먼저 채우고 나서 바로 요약을 시도한다.
       예전엔 "스냅샷 갱신 후 30초 뒤에 요약 실행"처럼 고정 지연으로 순서를
       흉내냈는데, KIS 응답이 느리면 30초 안에 스냅샷이 안 끝나 요약이 빈 채로
       스킵되곤 했다 — 순서를 직접 강제해서 "아직 준비 안 됨" 창을 최소화한다."""
    _refresh_index_snapshot()
    _run_summary_batch()


scheduler = BackgroundScheduler()


@app.on_event("startup")
def on_startup():
    scheduler.add_job(_refresh_index_snapshot, "interval", minutes=2, id="index_snapshot")
    scheduler.add_job(_run_summary_batch, "interval", hours=24, id="market_summary")
    scheduler.add_job(_poll_intraday_history, "interval", minutes=10, id="intraday_poll")
    scheduler.start()
    logger.info("스케줄러 시작 (지수 스냅샷 2분마다, 시장 요약 24시간마다, 분봉 적재 10분마다)")
    # 배치들이 기동 직후 동시에 KIS를 호출하면 토큰 발급이 겹쳐 실패할 수 있어 살짝 어긋나게 실행
    now = datetime.datetime.now()
    scheduler.add_job(_initial_snapshot_then_summary, "date", run_date=now, id="index_snapshot_initial")
    scheduler.add_job(_poll_intraday_history, "date", run_date=now + datetime.timedelta(seconds=10), id="intraday_poll_initial")


@app.on_event("shutdown")
def on_shutdown():
    scheduler.shutdown(wait=False)
    logger.info("graceful shutdown")
