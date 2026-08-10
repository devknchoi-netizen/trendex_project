import datetime
import threading
import time

import requests

from app.config import settings

# 토큰은 프로세스 메모리에만 캐시한다. 여러 레플리카로 뜨면(K8s) 레플리카마다
# 따로 발급되므로 만료 임박 시 짧게 중복 발급될 수 있음 — 필요해지면 Redis로 교체.
# 키 세트별로 따로 캐시(주 키/예비 키 전환 시 서로 덮어쓰지 않도록).
_KEY_SETS = [(settings.kis_app_key, settings.kis_app_secret)]
if settings.kis_app_key_2 and settings.kis_app_secret_2:
    _KEY_SETS.append((settings.kis_app_key_2, settings.kis_app_secret_2))

_token_cache = [{"token": None, "expires_at": 0} for _ in _KEY_SETS]
_active_key_idx = 0

REFRESH_MARGIN = 1800   # 만료 30분(1800초) 전이면 미리 재발급 (api/kis.py와 통일)

# 여러 레플리카/스레드가 동시에 KIS를 두드리면 TPS 제한(500)에 걸리기 쉬워
# 프로세스 내에서 호출 간격을 최소로 강제한다.
_MIN_CALL_INTERVAL = 0.35
_rate_lock = threading.Lock()
_last_call_at = 0.0

# KIS 서버 쪽 일시적 500대 오류(캐리어 자체 문제) 재시도 간격
_TRANSIENT_RETRY_DELAYS = (0.5, 1.0, 2.0)


def _throttle():
    global _last_call_at
    with _rate_lock:
        wait = _last_call_at + _MIN_CALL_INTERVAL - time.time()
        if wait > 0:
            time.sleep(wait)
        _last_call_at = time.time()


def get_access_token(force: bool = False, idx: int | None = None) -> tuple[str, int]:
    """(token, key_idx)를 반환. idx 미지정 시 현재 활성 키 세트 사용."""
    if idx is None:
        idx = _active_key_idx
    appkey, appsecret = _KEY_SETS[idx]
    if not appkey or not appsecret:
        raise RuntimeError("KIS_APP_KEY / KIS_APP_SECRET 이 설정되지 않았습니다.")

    cache = _token_cache[idx]
    now = time.time()
    if not force and cache["token"] and cache["expires_at"] - REFRESH_MARGIN > now:
        return cache["token"], idx

    res = requests.post(
        f"{settings.kis_base_url}/oauth2/tokenP",
        json={"grant_type": "client_credentials", "appkey": appkey, "appsecret": appsecret},
        headers={"content-type": "application/json"},
        timeout=10,
    )
    res.raise_for_status()
    data = res.json()
    cache["token"] = data["access_token"]
    cache["expires_at"] = now + int(data.get("expires_in", 86400))
    return cache["token"], idx


def _call_with_failover(build_request):
    """build_request(token, appkey, appsecret) -> requests.Response.
    401/403은 예비 키로 전환해 재시도, 5xx는 짧게 재시도(같은 키)한다."""
    global _active_key_idx

    token, idx = get_access_token()
    appkey, appsecret = _KEY_SETS[idx]
    _throttle()
    res = build_request(token, appkey, appsecret)

    if res.status_code in (401, 403) and len(_KEY_SETS) > 1:
        next_idx = (idx + 1) % len(_KEY_SETS)
        token, idx = get_access_token(force=True, idx=next_idx)
        _active_key_idx = idx
        appkey, appsecret = _KEY_SETS[idx]
        _throttle()
        res = build_request(token, appkey, appsecret)

    for delay in _TRANSIENT_RETRY_DELAYS:
        if res.status_code < 500:
            break
        time.sleep(delay)
        _throttle()
        res = build_request(token, appkey, appsecret)

    res.raise_for_status()
    return res


def get_index_price(code: str) -> dict:
    """국내 지수 시세 조회. code 예: KOSPI=0001, KOSDAQ=1001, KOSPI200=2001"""
    def build(token, appkey, appsecret):
        return requests.get(
            f"{settings.kis_base_url}/uapi/domestic-stock/v1/quotations/inquire-index-timeprice",
            headers={
                "content-type": "application/json; charset=utf-8",
                "authorization": f"Bearer {token}",
                "appkey": appkey,
                "appsecret": appsecret,
                "tr_id": "FHPUP02110200",
                "custtype": "P",
            },
            params={
                "FID_INPUT_HOUR_1": "60",
                "FID_INPUT_ISCD": code,
                "FID_COND_MRKT_DIV_CODE": "U",
            },
            timeout=10,
        )

    return _call_with_failover(build).json()


def get_overseas_index_price(code: str) -> dict:
    """해외 지수 시세 조회. code 예: DOW=.DJI, NASDAQ=COMP, S&P500=SPX, 필라델피아반도체=SOX"""
    today = datetime.date.today()
    start = today - datetime.timedelta(days=7)  # 휴장일 대비 여유

    def build(token, appkey, appsecret):
        return requests.get(
            f"{settings.kis_base_url}/uapi/overseas-price/v1/quotations/inquire-daily-chartprice",
            headers={
                "content-type": "application/json; charset=utf-8",
                "authorization": f"Bearer {token}",
                "appkey": appkey,
                "appsecret": appsecret,
                "tr_id": "FHKST03030100",
                "custtype": "P",
            },
            params={
                "FID_COND_MRKT_DIV_CODE": "N",  # N: 해외지수
                "FID_INPUT_ISCD": code,
                "FID_INPUT_DATE_1": start.strftime("%Y%m%d"),
                "FID_INPUT_DATE_2": today.strftime("%Y%m%d"),
                "FID_PERIOD_DIV_CODE": "D",
            },
            timeout=10,
        )

    return _call_with_failover(build).json()


def get_investor_trend(market: str = "ETF", upjong: str = "T000") -> dict:
    """투자자별 매매동향(시장별, 거래대금). market 예: ETF, 코스피=KSP, 코스닥=KSQ."""
    def build(token, appkey, appsecret):
        return requests.get(
            f"{settings.kis_base_url}/uapi/domestic-stock/v1/quotations/inquire-investor-time-by-market",
            headers={
                "content-type": "application/json; charset=utf-8",
                "authorization": f"Bearer {token}",
                "appkey": appkey,
                "appsecret": appsecret,
                "tr_id": "FHPTJ04030000",
                "custtype": "P",
            },
            params={
                "fid_input_iscd": market,
                "fid_input_iscd_2": upjong,
            },
            timeout=10,
        )

    return _call_with_failover(build).json()


def get_etf_trend(code: str = "069500", period: str = "D") -> dict:
    """ETF 기간별 시세(일/주/월/년봉). period: D/W/M/Y. 기본 KODEX200(069500).
       output1=현재 시세 요약, output2=기간 봉 배열(KIS는 최신→과거 순)."""
    today = datetime.date.today().strftime("%Y%m%d")

    def build(token, appkey, appsecret):
        return requests.get(
            f"{settings.kis_base_url}/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice",
            headers={
                "content-type": "application/json; charset=utf-8",
                "authorization": f"Bearer {token}",
                "appkey": appkey,
                "appsecret": appsecret,
                "tr_id": "FHKST03010100",
                "custtype": "P",
            },
            params={
                "FID_COND_MRKT_DIV_CODE": "J",
                "FID_INPUT_ISCD": code,
                "FID_INPUT_DATE_1": "20000101",
                "FID_INPUT_DATE_2": today,
                "FID_PERIOD_DIV_CODE": period,
                "FID_ORG_ADJ_PRC": "0",
            },
            timeout=10,
        )

    return _call_with_failover(build).json()


def get_etf_stocks(code: str = "069500") -> dict:
    """ETF 구성종목(PDF) 조회. output2 = 구성종목 배열(종목코드/종목명/현재가/대비/비중 등).
       기본 KODEX200(069500)."""
    def build(token, appkey, appsecret):
        return requests.get(
            f"{settings.kis_base_url}/uapi/etfetn/v1/quotations/inquire-component-stock-price",
            headers={
                "content-type": "application/json; charset=utf-8",
                "authorization": f"Bearer {token}",
                "appkey": appkey,
                "appsecret": appsecret,
                "tr_id": "FHKST121600C0",
                "custtype": "P",
            },
            params={
                "FID_COND_MRKT_DIV_CODE": "J",
                "FID_INPUT_ISCD": code,
                "FID_COND_SCR_DIV_CODE": "11216",
            },
            timeout=10,
        )

    return _call_with_failover(build).json()
