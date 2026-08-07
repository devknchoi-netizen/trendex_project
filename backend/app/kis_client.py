import datetime
import time

import requests

from app.config import settings

# 토큰은 프로세스 메모리에만 캐시한다. 여러 레플리카로 뜨면(K8s) 레플리카마다
# 따로 발급되므로 만료 임박 시 짧게 중복 발급될 수 있음 — 필요해지면 Redis로 교체.
_token_cache = {"token": None, "expires_at": 0}


def get_access_token(force: bool = False) -> str:
    if not settings.kis_app_key or not settings.kis_app_secret:
        raise RuntimeError("KIS_APP_KEY / KIS_APP_SECRET 이 설정되지 않았습니다.")

    now = time.time()
    if not force and _token_cache["token"] and _token_cache["expires_at"] - 60 > now:
        return _token_cache["token"]

    res = requests.post(
        f"{settings.kis_base_url}/oauth2/tokenP",
        json={
            "grant_type": "client_credentials",
            "appkey": settings.kis_app_key,
            "appsecret": settings.kis_app_secret,
        },
        headers={"content-type": "application/json"},
        timeout=10,
    )
    res.raise_for_status()
    data = res.json()
    _token_cache["token"] = data["access_token"]
    _token_cache["expires_at"] = now + int(data.get("expires_in", 86400))
    return _token_cache["token"]


def get_index_price(code: str) -> dict:
    """국내 지수 시세 조회. code 예: KOSPI=0001, KOSDAQ=1001, KOSPI200=2001"""
    token = get_access_token()
    res = requests.get(
        f"{settings.kis_base_url}/uapi/domestic-stock/v1/quotations/inquire-index-timeprice",
        headers={
            "content-type": "application/json; charset=utf-8",
            "authorization": f"Bearer {token}",
            "appkey": settings.kis_app_key,
            "appsecret": settings.kis_app_secret,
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
    res.raise_for_status()
    return res.json()


def get_overseas_index_price(code: str) -> dict:
    """해외 지수 시세 조회. code 예: DOW=.DJI, NASDAQ=COMP, S&P500=SPX, 필라델피아반도체=SOX"""
    token = get_access_token()
    today = datetime.date.today()
    start = today - datetime.timedelta(days=7)  # 휴장일 대비 여유
    res = requests.get(
        f"{settings.kis_base_url}/uapi/overseas-price/v1/quotations/inquire-daily-chartprice",
        headers={
            "content-type": "application/json; charset=utf-8",
            "authorization": f"Bearer {token}",
            "appkey": settings.kis_app_key,
            "appsecret": settings.kis_app_secret,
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
    res.raise_for_status()
    return res.json()
