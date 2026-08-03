import streamlit as st
import requests
import pandas as pd
# app/frontend/app.py 수정
import os
API_URL = os.getenv("API_URL", "http://localhost:8000")

# API_URL = "http://localhost:8000"

st.title("ETF/지수 트렌드 대시보드")

symbol = st.selectbox("종목 선택", ["KOSPI200", "KODEX반도체", "TIGER2차전지"])

res = requests.get(f"{API_URL}/api/etf/trend", params={"symbol": symbol})

if res.status_code == 200 and res.json():
    df = pd.DataFrame(res.json())
    df["date"] = pd.to_datetime(df["date"])
    st.line_chart(df.set_index("date")["price"])
else:
    st.warning("아직 데이터가 없습니다. 데이터를 먼저 넣어주세요.")