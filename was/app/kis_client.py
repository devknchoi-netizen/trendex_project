import datetime
import time

import requests

from app.config import settings

# 토큰은 프로세스 메모리에만 캐시한다. 여러 레플리카로 뜨면(K8s) 레플리카마다
# 따로 발급되므로 만료 임박 시 짧게 중복 발급될 수 있음 — 필요해지면 Redis로 교체.
_token_cache = {"token": None, "expires_at": 0}

REFRESH_MARGIN = 1800   # 만료 30분(1800초) 전이면 미리 재발급 (api/kis.py와 통일)


def get_access_token(force: bool = False) -> str:
    if not settings.kis_app_key or not settings.kis_app_secret:
        raise RuntimeError("KIS_APP_KEY / KIS_APP_SECRET 이 설정되지 않았습니다.")

    now = time.time()
    if not force and _token_cache["token"] and _token_cache["expires_at"] - REFRESH_MARGIN > now:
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


def get_investor_trend(market: str = "ETF", upjong: str = "T000") -> dict:
    """투자자별 매매동향(시장별, 거래대금). market 예: ETF, 코스피=KSP, 코스닥=KSQ."""
    token = get_access_token()
    res = requests.get(
        f"{settings.kis_base_url}/uapi/domestic-stock/v1/quotations/inquire-investor-time-by-market",
        headers={
            "content-type": "application/json; charset=utf-8",
            "authorization": f"Bearer {token}",
            "appkey": settings.kis_app_key,
            "appsecret": settings.kis_app_secret,
            "tr_id": "FHPTJ04030000",
            "custtype": "P",
        },
        params={
            "fid_input_iscd": market,
            "fid_input_iscd_2": upjong,
        },
        timeout=10,
    )
    res.raise_for_status()
    return res.json()


def get_etf_trend(code: str = "069500", period: str = "D") -> dict:
    """ETF 기간별 시세(일/주/월/년봉). period: D/W/M/Y. 기본 KODEX200(069500).
       output1=현재 시세 요약, output2=기간 봉 배열(KIS는 최신→과거 순)."""
    token = get_access_token()
    today = datetime.date.today().strftime("%Y%m%d")
    res = requests.get(
        f"{settings.kis_base_url}/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice",
        headers={
            "content-type": "application/json; charset=utf-8",
            "authorization": f"Bearer {token}",
            "appkey": settings.kis_app_key,
            "appsecret": settings.kis_app_secret,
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
    res.raise_for_status()
    return res.json()


def get_etf_stocks(code: str = "069500") -> dict:
    """ETF 구성종목(PDF) 조회. output2 = 구성종목 배열(종목코드/종목명/현재가/대비/비중 등).
       기본 KODEX200(069500)."""
    token = get_access_token()
    res = requests.get(
        f"{settings.kis_base_url}/uapi/etfetn/v1/quotations/inquire-component-stock-price",
        headers={
            "content-type": "application/json; charset=utf-8",
            "authorization": f"Bearer {token}",
            "appkey": settings.kis_app_key,
            "appsecret": settings.kis_app_secret,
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
    res.raise_for_status()
    return res.json()
