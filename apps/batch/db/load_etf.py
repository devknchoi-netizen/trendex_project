"""
data/ 아래 날짜 폴더 중, DB의 etf.등록일 에 아직 없는 날짜만 골라 적재.
(apps/api/db/load_etf.py 와 동일 — batch 컨테이너에서 크롤링 직후 바로 이어서 실행)

실행(프로젝트 루트에서):  python -m db.load_etf
"""
import os
import re

import pandas as pd
from sqlalchemy import create_engine
from dotenv import load_dotenv

# 패키지(python -m db.load_etf) / 직접 실행(python db/load_etf.py) 둘 다 지원
try:
    from db.transform import build_etf
except ImportError:
    from transform import build_etf

load_dotenv()

# 개발용 DB 계정(코드에 고정). .env 가 있으면 그 값이 우선 적용됨.
DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_PORT = os.environ.get("DB_PORT", "3306")
DB_NAME = os.environ.get("DB_NAME", "etf")
DB_USER = os.environ.get("DB_USER", "admin")
DB_PASS = os.environ.get("DB_PASS", "devpass")


def get_engine():
    return create_engine(
        f"mysql+pymysql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4")

def existing_dates(engine) -> set:
    """DB에 이미 적재된 등록일들을 'YYYYMMDD' 집합으로. 테이블 없으면 빈 집합."""
    try:
        df = pd.read_sql("SELECT DISTINCT 등록일 FROM etf", engine)
        return {pd.to_datetime(d).strftime("%Y%m%d") for d in df["등록일"]}
    except Exception:
        return set()   # etf 테이블이 아직 없음(첫 실행)


def date_folders(data_dir: str = "data") -> list:
    """data/ 아래 'YYYYMMDD' 형식 폴더명 목록(정렬)."""
    return sorted(
        d for d in os.listdir(data_dir)
        if re.fullmatch(r"\d{8}", d) and os.path.isdir(os.path.join(data_dir, d))
    )


def main():
    engine = get_engine()
    done = existing_dates(engine)                          # 이미 있는 날짜
    todo = [d for d in date_folders() if d not in done]    # 새 날짜만

    if not todo:
        print("새로 적재할 날짜 없음 (DB가 최신)")
        return

    for date in todo:
        df = build_etf(date)                               # csv 병합·가공
        df.to_sql("etf", engine, if_exists="append", index=False)   # 적재
        print(f"[적재] {date}: {len(df)}행")
    print(f"완료: {todo}")


if __name__ == "__main__":
    main()
