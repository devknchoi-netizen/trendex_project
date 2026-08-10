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

# /api/v1/index/series 콜드스타트 폴백 전용 — 그 외에는 아래 _index_snapshot을 쓴다.
_index_cache = TTLCache(maxsize=len(INDEX_CODES), ttl=settings.price_cache_ttl)
_summary_state = {"text": None, "generated_at": None}

# 요청마다 KIS를 직접 부르는 대신, 스케줄러가 주기적으로 미리 갱신해 여기 저장하고
# 엔드포인트는 이 스냅샷만 읽는다. 사용자 트래픽량이 KIS 호출 빈도에 영향을 안 주게
# 분리해서, 페이지 로드가 몰려도 KIS TPS 제한에 안 걸리게 하기 위함.
_index_snapshot: dict[str, dict] = {}


@cached(_index_cache)
def _fetch_index_price(name: str) -> dict:
    if name in DOMESTIC_INDEX_CODES:
        return get_index_price(DOMESTIC_INDEX_CODES[name])
    return get_overseas_index_price(OVERSEAS_INDEX_CODES[name])


def _extract_price_fields(code: str, data: dict) -> dict:
    if code in DOMESTIC_INDEX_CODES:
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
    """모든 지수를 순차적으로 갱신해 _index_snapshot에 저장한다.
       개별 지수가 실패해도 나머지는 계속 진행하고, 실패한 지수는 마지막으로
       성공한 값을 그대로 둔다(끊기지 않고 약간 오래된 값을 보여주는 게 낫다)."""
    for name in INDEX_CODES:
        try:
            if name in DOMESTIC_INDEX_CODES:
                data = get_index_price(DOMESTIC_INDEX_CODES[name])
            else:
                data = get_overseas_index_price(OVERSEAS_INDEX_CODES[name])
            _index_snapshot[name] = _extract_price_fields(name, data)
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
        # 기동 직후 첫 스케줄 갱신이 아직 안 끝난 극히 짧은 순간에만 발생.
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready", "reason": "지수 스냅샷을 아직 준비 중입니다"}

    return {"code": code, **snap}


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
    """지수 스냅샷(_index_snapshot)을 근거로 Bedrock 시장 요약을 생성해 메모리에 캐시한다.
       요청 시점이 아니라 스케줄러가 주기적으로(1일 1회) 미리 실행한다."""
    try:
        if not _index_snapshot:
            raise RuntimeError("지수 스냅샷이 아직 비어있음 — _refresh_index_snapshot 먼저 필요")
        _summary_state["text"] = generate_market_summary(dict(_index_snapshot))
        _summary_state["generated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        logger.info("시장 요약 배치 완료")
    except Exception:
        logger.exception("시장 요약 배치 실패")


scheduler = BackgroundScheduler()


@app.on_event("startup")
def on_startup():
    scheduler.add_job(_refresh_index_snapshot, "interval", minutes=2, id="index_snapshot")
    scheduler.add_job(_run_summary_batch, "interval", hours=24, id="market_summary")
    scheduler.add_job(_poll_intraday_history, "interval", minutes=10, id="intraday_poll")
    scheduler.start()
    logger.info("스케줄러 시작 (지수 스냅샷 2분마다, 시장 요약 24시간마다, 분봉 적재 10분마다)")
    # 배치들이 기동 직후 동시에 KIS를 호출하면 토큰 발급이 겹쳐 실패할 수 있어 살짝 어긋나게 실행.
    # 지수 스냅샷을 제일 먼저 채워야 요약 배치가 빈 스냅샷으로 실패하지 않는다.
    now = datetime.datetime.now()
    scheduler.add_job(_refresh_index_snapshot, "date", run_date=now, id="index_snapshot_initial")
    scheduler.add_job(_poll_intraday_history, "date", run_date=now, id="intraday_poll_initial")
    scheduler.add_job(
        _run_summary_batch, "date",
        run_date=now + datetime.timedelta(seconds=30), id="market_summary_initial",
    )


@app.on_event("shutdown")
def on_shutdown():
    scheduler.shutdown(wait=False)
    logger.info("graceful shutdown")
