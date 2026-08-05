import os
import requests
import streamlit as st

WAS_URL = os.environ["WAS_URL"]  # 예: http://was-service:8000

st.title("TrendeX 대시보드")
if st.button("데이터 조회"):
    response = requests.get(f"{WAS_URL}/api/summary", timeout=5)
    st.json(response.json())