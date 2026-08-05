FROM python:3.12-slim
WORKDIR /app

# 적재에 필요한 라이브러리 (transform: pandas/numpy, load: sqlalchemy/pymysql)
RUN pip install --no-cache-dir pandas numpy sqlalchemy pymysql python-dotenv

COPY db ./db

# data/ 아래 날짜 폴더 중 DB에 없는 것만 적재하고 종료
CMD ["python", "-m", "db.load_etf"]
