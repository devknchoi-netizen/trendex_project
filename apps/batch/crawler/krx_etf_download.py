"""
KRX Data Marketplace(data.krx.co.kr)에서 ETF 전종목기본정보/전종목시세를 자동 다운로드.

pykrx가 이미 KRX 로그인 + 세션 유지 로직을 구현해뒀어서 그걸 그대로 쓰고,
반환되는 DataFrame 컬럼명만 기존 수동 다운로드 CSV(data/<날짜>/basic_*.csv,
sise_*.csv) 헤더에 맞게 바꿔서 저장한다. 그래서 김태원님의 db/transform.py,
db/load_etf.py는 전혀 수정할 필요가 없다 — 이 스크립트가 만드는 파일이
지금까지 KRX 사이트에서 수동으로 받던 파일을 그대로 대체한다.

전제: KRX Data Marketplace 회원 로그인이 있어야 데이터가 열림(비로그인은 차단됨).
      KRX_ID / KRX_PW 환경변수 필요 (crawler/.env, 커밋 금지).

사용:  python -m crawler.krx_etf_download 20260805
"""
import os
import sys

from dotenv import load_dotenv
from pykrx.website.krx.etx.core import ETF_전종목기본종목, 전종목시세_ETF

load_dotenv()

# 원본 CSV 헤더 순서 그대로 매핑 (KRX raw 필드명 -> CSV 컬럼명)
BASIC_COLUMNS = {
    "ISU_CD": "표준코드",
    "ISU_SRT_CD": "단축코드",
    "ISU_NM": "한글종목명",
    "ISU_ABBRV": "한글종목약명",
    "ISU_ENG_NM": "영문종목명",
    "LIST_DD": "상장일",
    "ETF_OBJ_IDX_NM": "기초지수명",
    "IDX_CALC_INST_NM1": "지수산출기관",
    "IDX_CALC_INST_NM2": "추적배수",
    "ETF_REPLICA_METHD_TP_CD": "복제방법",
    "IDX_MKT_CLSS_NM": "기초시장분류",
    "IDX_ASST_CLSS_NM": "기초자산분류",
    "LIST_SHRS": "상장좌수",
    "COM_ABBRV": "운용사",
    "CU_QTY": "CU수량",
    "ETF_TOT_FEE": "총보수",
    "TAX_TP_CD": "과세유형",
}

SISE_COLUMNS = {
    "ISU_SRT_CD": "종목코드",
    "ISU_ABBRV": "종목명",
    "TDD_CLSPRC": "종가",
    "CMPPREVDD_PRC": "대비",
    "FLUC_RT": "등락률",
    "NAV": "순자산가치(NAV)",
    "TDD_OPNPRC": "시가",
    "TDD_HGPRC": "고가",
    "TDD_LWPRC": "저가",
    "ACC_TRDVOL": "거래량",
    "ACC_TRDVAL": "거래대금",
    "MKTCAP": "시가총액",
    "INVSTASST_NETASST_TOTAMT": "순자산총액",
    "LIST_SHRS": "상장좌수",
    "IDX_IND_NM": "기초지수_지수명",
    "OBJ_STKPRC_IDX": "기초지수_종가",
    "CMPPREVDD_IDX": "기초지수_대비",
    "FLUC_RT1": "기초지수_등락률",
}


def _save(df, columns_map: dict, out_path: str):
    df = df[list(columns_map)].rename(columns=columns_map)
    df.to_csv(out_path, index=False, encoding="euc-kr")


def download(trd_dd: str):
    if not os.environ.get("KRX_ID") or not os.environ.get("KRX_PW"):
        # KRX 계정이 아직 없어도 CronJob 자체는 실패로 남지 않도록 건너뛴다.
        # (db.load_etf는 data/<날짜> 폴더가 없으면 "새로 적재할 날짜 없음"으로 조용히 끝난다)
        print("[건너뜀] KRX_ID / KRX_PW 환경변수가 없어 다운로드를 생략합니다 (crawler/.env 참고).")
        return

    out_dir = f"data/{trd_dd}"
    os.makedirs(out_dir, exist_ok=True)

    basic = ETF_전종목기본종목().fetch()
    _save(basic, BASIC_COLUMNS, f"{out_dir}/basic_{trd_dd}.csv")
    print(f"[다운로드 완료] {out_dir}/basic_{trd_dd}.csv ({len(basic)}행)")

    sise = 전종목시세_ETF().fetch(trd_dd)
    _save(sise, SISE_COLUMNS, f"{out_dir}/sise_{trd_dd}.csv")
    print(f"[다운로드 완료] {out_dir}/sise_{trd_dd}.csv ({len(sise)}행)")


if __name__ == "__main__":
    date = sys.argv[1] if len(sys.argv) > 1 else None
    if not date:
        print("사용법: python -m crawler.krx_etf_download 20260805")
        sys.exit(1)
    download(date)
