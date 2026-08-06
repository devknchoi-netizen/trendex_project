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
from app.kis_client import get_index_price, get_overseas_index_price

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

_index_cache = TTLCache(maxsize=len(INDEX_CODES), ttl=settings.price_cache_ttl)
_summary_state = {"text": None, "generated_at": None}


@cached(_index_cache)
def _fetch_index_price(name: str) -> dict:
    if name in DOMESTIC_INDEX_CODES:
        return get_index_price(DOMESTIC_INDEX_CODES[name])
    return get_overseas_index_price(OVERSEAS_INDEX_CODES[name])


@app.get("/health/live")
def health_live():
    # 프로세스 생존만 확인한다. 외부 API(KIS/Bedrock) 상태는 절대 검사하지 않는다.
    return {"status": "ok"}


@app.get("/health/ready")
def health_ready(response: Response):
    # KIS 자격증명이 없어도 파드는 Ready로 취급한다 (쿠버네티스 readinessProbe가
    # 이 값 때문에 영원히 막히는 걸 방지). KIS 키가 없으면 /api/v1/index 등
    # KIS 의존 엔드포인트만 호출 시점에 개별적으로 실패한다.
    if not settings.kis_app_key or not settings.kis_app_secret:
        logger.warning("KIS credentials missing — was는 뜨지만 KIS 관련 기능은 비활성 상태")
    return {"status": "ready"}


@app.get("/api/v1/index")
def index_price(code: str = "KOSPI"):
    if code not in INDEX_CODES:
        raise HTTPException(status_code=400, detail=f"code는 {list(INDEX_CODES)} 중 하나여야 합니다")
    try:
        data = _fetch_index_price(code)
    except Exception as exc:
        logger.warning("KIS 조회 실패(%s): %s", code, exc)
        raise HTTPException(status_code=502, detail="KIS API 조회 실패") from exc

    if code in DOMESTIC_INDEX_CODES:
        output = data.get("output1") or data.get("output") or {}
        if isinstance(output, list):
            output = output[0] if output else {}
        price, change, change_rate = (
            output.get("bstp_nmix_prpr"),
            output.get("bstp_nmix_prdy_vrss"),
            output.get("bstp_nmix_prdy_ctrt"),
        )
    else:
        output = data.get("output1") or {}
        price, change, change_rate = (
            output.get("ovrs_nmix_prpr"),
            output.get("ovrs_nmix_prdy_vrss"),
            output.get("prdy_ctrt"),
        )

    return {"code": code, "price": price, "change": change, "change_rate": change_rate}


def _parse_intraday_points(data: dict) -> list[dict]:
    bars = data.get("output") or []
    points = [
        {"time": f"{b['bsop_hour'][:2]}:{b['bsop_hour'][2:4]}", "price": float(b["bstp_nmix_prpr"])}
        for b in bars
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
def index_series(code: str = "KOSPI"):
    """당일 분봉 시계열. SQLite에 쌓인 오늘치를 반환하고, 아직 아무것도
       없으면(막 기동한 경우) KIS 최근 100분 호출로 즉석 시딩한다.
       국내 지수만 지원 — KIS 해당 엔드포인트가 국내는 분봉을, 해외는 일봉만 주기 때문."""
    if code not in DOMESTIC_INDEX_CODES:
        raise HTTPException(status_code=400, detail=f"code는 {list(DOMESTIC_INDEX_CODES)} 중 하나여야 합니다")

    points = load_today(code)
    if points:
        return {"code": code, "points": points}

    try:
        data = _fetch_index_price(code)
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
    try:
        snapshots = {name: _fetch_index_price(name) for name in INDEX_CODES}
        _summary_state["text"] = generate_market_summary(snapshots)
        _summary_state["generated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        logger.info("시장 요약 배치 완료")
    except Exception:
        logger.exception("시장 요약 배치 실패")


scheduler = BackgroundScheduler()


@app.on_event("startup")
def on_startup():
    scheduler.add_job(_run_summary_batch, "interval", hours=24, id="market_summary")
    scheduler.add_job(_poll_intraday_history, "interval", minutes=10, id="intraday_poll")
    scheduler.start()
    logger.info("스케줄러 시작 (시장 요약 24시간마다, 분봉 적재 10분마다)")
    # 두 배치가 기동 직후 동시에 KIS를 호출하면 토큰 발급이 겹쳐 실패할 수 있어 살짝 어긋나게 실행
    now = datetime.datetime.now()
    scheduler.add_job(_poll_intraday_history, "date", run_date=now, id="intraday_poll_initial")
    scheduler.add_job(
        _run_summary_batch, "date",
        run_date=now + datetime.timedelta(seconds=20), id="market_summary_initial",
    )


@app.on_event("shutdown")
def on_shutdown():
    scheduler.shutdown(wait=False)
    logger.info("graceful shutdown")
