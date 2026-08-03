# app/pipeline/excel_import.py
import pandas as pd
from sqlalchemy import create_engine
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./local.db")
engine = create_engine(DATABASE_URL)

df = pd.read_excel("etf_data.xlsx")  # 열: date, symbol, price, change_rate
df.to_sql("etf_prices", engine, if_exists="append", index=False)