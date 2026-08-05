FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health')" || exit 1
    # ↑ was의 Dockerfile에는 없던 줄. Streamlit이 기본 제공하는 /_stcore/health 경로로
    # "이 컨테이너 자체"가 30초마다 스스로 상태를 체크(Docker 레벨 헬스체크)

CMD ["streamlit", "run", "app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0", \
     "--server.headless=true"]
     # ↑ uvicorn 대신 streamlit run 명령으로 8501 포트에 계속 띄워둠