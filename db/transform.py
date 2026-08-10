
"""
data/<날짜>/ 의 원본 csv(basic, sise, 상품검색)를 병합·가공해
하나의 ETF DataFrame으로 만드는 모듈. (etf_dashboard.ipynb 로직 이식)

사용:  from db.transform import build_etf
       df = build_etf("20260731")
"""
import os
from datetime import datetime

import pandas as pd

# 해외 ETF의 국가 판별용 키워드 — 기초시장분류가 "국내"가 아닐 때만 적용.
# 상품명/기초지수명에 키워드가 없으면(MSCI World, TDF, 금/원자재, 매핑 안 된 개별국가 등)
# 특정 국가로 억지로 우기지 않고 "글로벌"로 분류한다.
_해외_국가_키워드 = [
    ("미국", ["미국", "S&P", "나스닥", "다우존스", "다우", "엔비디아", "테슬라", "US ", "America", "Nasdaq", "필라델피아"]),
    ("중국", ["중국", "차이나", "CSI", "항셍", "상해", "심천", "China"]),
    ("일본", ["일본", "니케이", "재팬", "Japan", "TOPIX"]),
    ("유럽", ["유럽", "유로", "독일", "프랑스", "영국", "EURO", "STOXX", "Europe"]),
    ("인도", ["인도", "India", "Nifty"]),
]


def _classify_country(row) -> str:
    if row.get("기초시장분류") == "국내":
        return "한국"
    text = f"{row.get('기초지수명') or ''} {row.get('한글종목약명') or ''}"
    for country, keywords in _해외_국가_키워드:
        if any(k in text for k in keywords):
            return country
    return "글로벌"


# sise_*.csv(KRX 시세)의 숫자 필드가 "7,755"처럼 천단위 콤마가 섞인 문자열로
# 내려온다. 콤마가 안 지워진 채로 MySQL BIGINT/DOUBLE 컬럼에 들어가면, MySQL이
# 문자열→숫자 암묵적 변환에서 콤마를 만나는 순간 그 앞자리만 취하고 잘라버려서
# "7,755"가 "7"로 저장되는 조용한 데이터 손상이 생긴다(에러 없이 발생 - 발견하기
# 어려움). 병합 직후 숫자 컬럼을 전부 명시적으로 정리해서 이 문제를 막는다.
_숫자_컬럼 = [
    "종가", "대비", "시가", "고가", "저가", "거래량", "거래대금", "시가총액", "상장좌수",
    "순자산가치(NAV)", "기초지수_종가", "기초지수_대비", "기초지수_등락률",
]


def _clean_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(
        series.astype(str).str.replace(",", "", regex=False).str.strip(),
        errors="coerce",
    )


def build_etf(date: str, data_dir: str = "data") -> pd.DataFrame:
    """data/<date>/ 의 csv들을 읽어 병합·가공한 DataFrame 반환.
       date: 'YYYYMMDD' (폴더명)."""
    path = os.path.join(data_dir, date)

    # 1) 원본 3파일 읽기 (euc-kr)
    basic = pd.read_csv(os.path.join(path, f"basic_{date}.csv"), encoding="euc-kr")
    price = pd.read_csv(os.path.join(path, f"sise_{date}.csv"), encoding="euc-kr").drop(columns="순자산총액")
    search = pd.read_csv(os.path.join(path, "상품검색.csv"), encoding="euc-kr")

    # 2) 병합
    search_col = search.columns.difference(["수익률(최근 1년)", "기초지수"])
    basic_col = ["단축코드", "한글종목약명", "추적배수", "CU수량",
                 "기초시장분류", "기초자산분류", "기초지수명", "지수산출기관"]
    etf = search[search_col].merge(price, on=["종목코드", "종목명"], how="inner")
    etf = etf.merge(basic[basic_col], left_on=["종목코드", "종목명"],
                    right_on=["단축코드", "한글종목약명"], how="inner")

    # 3) 가공: 분류체계 분리 / 추적배수 코드화
    etf[["대분류", "중분류", "소분류"]] = etf.pop("분류체계").str.split("-", expand=True)
    etf["추적배수"] = etf["추적배수"].map(
        {"일반": "x1", "2X 레버리지": "x2", "1X 인버스": "-1", "2X 인버스": "-2"})

    # 4) 국가/업종 — 실제 KRX 분류 근거로 산출 (예전엔 랜덤 배정이었음)
    #    국가: 기초시장분류(국내/해외) + 기초지수명·종목명 키워드 매칭
    #    업종: 상품검색.csv의 분류체계(대분류-중분류-소분류) 중 "업종섹터"인 것만 소분류를 그대로 사용
    etf["국가"] = etf.apply(_classify_country, axis=1)
    etf["업종"] = etf["소분류"].where(etf["중분류"] == "업종섹터", "기타")

    # 4-1) sise 숫자 필드의 콤마 제거 (위 설명 참고)
    for col in _숫자_컬럼:
        if col in etf.columns:
            etf[col] = _clean_numeric(etf[col])

    # 5) 등록일 = 폴더 날짜 (어떤 날짜의 데이터인지 구분)
    etf["등록일"] = datetime.strptime(date, "%Y%m%d").date()

    return etf
