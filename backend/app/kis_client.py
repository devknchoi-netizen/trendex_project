import datetime
import threading
import time

import requests

from app.config import settings

# 키 세트 목록 — 주 키(0) 먼저 시도하고, 비어있지 않으면 보조 키(1)를 폴백으로 둔다.
_KEY_SETS = [(settings.kis_app_key, settings.kis_app_secret)]
if settings.kis_app_key_2 and settings.kis_app_secret_2:
    _KEY_SETS.append((settings.kis_app_key_2, settings.kis_app_secret_2))

# 토큰은 프로세스 메모리에만 캐시한다. 여러 레플리카로 뜨면(K8s) 레플리카마다
# 따로 발급되므로 만료 임박 시 짧게 중복 발급될 수 있음 — 필요해지면 Redis로 교체.
_token_cache = {"token": None, "expires_at": 0, "key_index": 0}


def _issue_token(key_index: int) -> dict:
    appkey, appsecret = _KEY_SETS[key_index]
    res = requests.post(
        f"{settings.kis_base_url}/oauth2/tokenP",
        json={"grant_type": "client_credentials", "appkey": appkey, "appsecret": appsecret},
        headers={"content-type": "application/json"},
        timeout=10,
    )
    res.raise_for_status()
    return res.json()


def get_access_token(force: bool = False) -> tuple[str, int]:
    """(token, key_index) 반환. force=True면 현재 키를 건너뛰고 다음 키로 전환을 시도한다."""
    if not _KEY_SETS[0][0] or not _KEY_SETS[0][1]:
        raise RuntimeError("KIS_APP_KEY / KIS_APP_SECRET 이 설정되지 않았습니다.")

    now = time.time()
    if not force and _token_cache["token"] and _token_cache["expires_at"] - 60 > now:
        return _token_cache["token"], _token_cache["key_index"]

    start = (_token_cache["key_index"] + 1) % len(_KEY_SETS) if force else _token_cache["key_index"]
    last_exc: Exception | None = None
    for offset in range(len(_KEY_SETS)):
        idx = (start + offset) % len(_KEY_SETS)
        try:
            data = _issue_token(idx)
        except requests.exceptions.RequestException as exc:
            last_exc = exc
            continue
        _token_cache["token"] = data["access_token"]
        _token_cache["expires_at"] = now + int(data.get("expires_in", 86400))
        _token_cache["key_index"] = idx
        return _token_cache["token"], idx

    raise last_exc


# 해외지수 5종을 프론트에서 한꺼번에(Promise.all) 요청하면 같은 앱키로 짧은
# 시간에 여러 건이 몰려 KIS의 초당 호출 제한(TPS)에 걸려 500이 난다.
# 재시도만으론 부족해서, 이 프로세스 안에서 나가는 모든 KIS 호출 사이에
# 최소 간격을 강제하는 락을 둔다 — pod 1개당 처리량은 줄지만 TPS 제한은 피한다.
_MIN_CALL_INTERVAL = 0.35  # 초
_rate_lock = threading.Lock()
_last_call_at = 0.0


def _throttle():
    global _last_call_at
    with _rate_lock:
        wait = _last_call_at + _MIN_CALL_INTERVAL - time.time()
        if wait > 0:
            time.sleep(wait)
        _last_call_at = time.time()


_TRANSIENT_RETRY_DELAYS = (0.5, 1.0, 2.0)


def _call_with_failover(request_fn):
    """request_fn(token, appkey, appsecret) -> requests.Response.
       401/403(키/토큰 거부)이면 다음 키로 전환해 재시도하고,
       5xx(TPS 초과 등 KIS 서버 쪽 일시적 오류)면 대기 후 재시도한다."""
    token, idx = get_access_token()
    appkey, appsecret = _KEY_SETS[idx]
    _throttle()
    res = request_fn(token, appkey, appsecret)

    if res.status_code in (401, 403) and len(_KEY_SETS) > 1:
        token, idx = get_access_token(force=True)
        appkey, appsecret = _KEY_SETS[idx]
        _throttle()
        res = request_fn(token, appkey, appsecret)

    for delay in _TRANSIENT_RETRY_DELAYS:
        if res.status_code < 500:
            break
        time.sleep(delay)
        _throttle()
        res = request_fn(token, appkey, appsecret)

    res.raise_for_status()
    return res


def get_index_price(code: str) -> dict:
    """국내 지수 시세 조회. code 예: KOSPI=0001, KOSDAQ=1001, KOSPI200=2001"""
    def call(token, appkey, appsecret):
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

    return _call_with_failover(call).json()


def get_overseas_index_price(code: str) -> dict:
    """해외 지수 시세 조회. code 예: DOW=.DJI, NASDAQ=COMP, S&P500=SPX, 필라델피아반도체=SOX"""
    today = datetime.date.today()
    start = today - datetime.timedelta(days=7)  # 휴장일 대비 여유

    def call(token, appkey, appsecret):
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

    return _call_with_failover(call).json()
