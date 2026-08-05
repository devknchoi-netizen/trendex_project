"""
한국투자증권(KIS) API 클라이언트.
- get_access_token(): 토큰 발급/캐시/자동 재발급 (24h 만료)
- get_jisu_price(): 국내지수 시세 조회
"""
import os
import time
import requests
from dotenv import load_dotenv

load_dotenv()   # .env 로드 (APP_KEY_REAL / APP_SECRET_REAL 필요)

APP_KEY = os.environ.get("APP_KEY_REAL")
APP_SECRET = os.environ.get("APP_SECRET_REAL")
BASE = "https://openapi.koreainvestment.com:9443"

# 토큰을 메모리(변수)에만 저장 — 디스크 파일 없음
# ※ EKS(여러 pod)로 가면 이 _cache 부분만 Redis로 바꾸면 됨
_cache = {"token": None, "expires_at": 0}


def get_access_token(force: bool = False) -> str:
    """유효한 토큰 반환. 메모리 캐시가 만료 전이면 재사용, 아니면 새로 발급.
       force=True 면 무조건 새로 발급 (스케줄러가 사용)."""
    if not APP_KEY or not APP_SECRET:
        raise RuntimeError("APP_KEY_REAL / APP_SECRET_REAL 이 .env에 없습니다.")

    now = time.time()
    # 1) 메모리에 유효한 토큰이 있으면 재사용 (만료 60초 여유)
    if not force and _cache["token"] and _cache["expires_at"] - 60 > now:
        return _cache["token"]

    # 2) 새로 발급
    res = requests.post(
        f"{BASE}/oauth2/tokenP",
        json={"grant_type": "client_credentials", "appkey": APP_KEY, "appsecret": APP_SECRET},
        headers={"content-type": "application/json"},
    )
    res.raise_for_status()
    data = res.json()
    _cache["token"] = data["access_token"]
    _cache["expires_at"] = now + int(data.get("expires_in", 86400))   # 보통 86400초(24h)
    print(f"[KIS] 토큰 재발급 완료 (만료: {time.ctime(_cache['expires_at'])})")
    return _cache["token"]


def get_jisu_price(token: str, code: str) -> dict:
    """국내지수 시세 조회. code 예: KOSPI=0001, KOSDAQ=1001, KOSPI200=2001"""
    res = requests.get(
        f"{BASE}/uapi/domestic-stock/v1/quotations/inquire-index-timeprice",
        headers={
            "content-type": "application/json; charset=utf-8",
            "authorization": f"Bearer {token}",
            "appkey": APP_KEY,
            "appsecret": APP_SECRET,
            "tr_id": "FHPUP02110200",
            "custtype": "P",
        },
        params={
            "FID_INPUT_HOUR_1": "60",
            "FID_INPUT_ISCD": code,
            "FID_COND_MRKT_DIV_CODE": "U",
        },
    )
    res.raise_for_status()
    return res.json()
