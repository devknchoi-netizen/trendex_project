import logging

from apscheduler.schedulers.background import BackgroundScheduler
from cachetools import TTLCache, cached
from fastapi import FastAPI, HTTPException, Response, status
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from app.bedrock import generate_market_summary
from app.config import settings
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
    if not settings.kis_app_key or not settings.kis_app_secret:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready", "reason": "KIS credentials missing"}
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
    import datetime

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
    scheduler.start()
    logger.info("스케줄러 시작 (시장 요약 24시간마다 갱신)")
    scheduler.add_job(_run_summary_batch, id="market_summary_initial")  # 기동 직후 1회 즉시 실행


@app.on_event("shutdown")
def on_shutdown():
    scheduler.shutdown(wait=False)
    logger.info("graceful shutdown")
