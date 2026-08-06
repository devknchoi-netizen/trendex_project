"""
data/<날짜>/ 의 원본 csv(basic, sise)를 병합·가공해 하나의 ETF DataFrame으로 만드는 모듈.
(apps/api/db/transform.py 의 batch 전용 버전)

원래 버전은 상품검색.csv(수동 다운로드 전용 파일)도 함께 썼지만, 자동 크롤러
(crawler/krx_etf_download.py)가 그 파일은 만들지 않으므로 여기서는 사용하지 않는다.
basic/sise만으로 채울 수 있는 컬럼은 그쪽에서 가져오고, 대체 데이터가 없는
컬럼(분류체계/추적오차/괴리율/변동성)은 기본값으로 채운다. 나중에 이 데이터도
자동으로 받아오게 되면 3번 블록만 실제 값으로 교체하면 된다.

사용:  from db.transform import build_etf
       df = build_etf("20260731")
"""
import os
from datetime import datetime

import numpy as np
import pandas as pd

# 임의 분류(데모용) — 시드 고정
_국가목록 = ["한국", "중국", "미국", "일본", "유럽"]
_업종목록 = ["반도체", "2차전지", "자동차", "AI", "게임", "제약", "은행", "증권", "보험", "음식료"]


def build_etf(date: str, data_dir: str = "data") -> pd.DataFrame:
    """data/<date>/ 의 csv들을 읽어 병합·가공한 DataFrame 반환.
       date: 'YYYYMMDD' (폴더명)."""
    path = os.path.join(data_dir, date)

    # 1) 원본 2파일 읽기 (euc-kr)
    basic = pd.read_csv(os.path.join(path, f"basic_{date}.csv"), encoding="euc-kr")
    price = pd.read_csv(os.path.join(path, f"sise_{date}.csv"), encoding="euc-kr")

    # 2) 병합 — 종목코드/종목명은 sise(price) 기준, 나머지는 basic에서 가져옴
    basic_col = ["단축코드", "한글종목약명", "추적배수", "CU수량", "운용사",
                 "기초시장분류", "기초자산분류", "기초지수명", "지수산출기관",
                 "상장일", "복제방법", "총보수", "과세유형"]
    etf = price.merge(basic[basic_col], left_on=["종목코드", "종목명"],
                       right_on=["단축코드", "한글종목약명"], how="inner")

    # 3) 상품검색.csv에만 있던, 대체 불가능한 컬럼은 기본값으로 채운다
    etf["분류체계"] = "미분류-미분류-미분류"
    etf["추적오차"] = np.nan
    etf["괴리율"] = np.nan
    etf["변동성"] = "정보없음"

    # 4) 가공: 분류체계 분리 / 추적배수 코드화
    etf[["대분류", "중분류", "소분류"]] = etf.pop("분류체계").str.split("-", expand=True)
    etf["추적배수"] = etf["추적배수"].map(
        {"일반": "x1", "2X 레버리지": "x2", "1X 인버스": "-1", "2X 인버스": "-2"})

    # 5) 임의 국가/업종 (데모)
    rng = np.random.default_rng(42)
    etf["국가"] = rng.choice(_국가목록, size=len(etf))
    etf["업종"] = rng.choice(_업종목록, size=len(etf))

    # 6) 등록일 = 폴더 날짜 (어떤 날짜의 데이터인지 구분)
    etf["등록일"] = datetime.strptime(date, "%Y%m%d").date()

    return etf
