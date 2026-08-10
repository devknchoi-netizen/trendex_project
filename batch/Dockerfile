# KRX 크롤링(crawler/) + RDS 적재(db/)를 하루 1회 실행하는 CronJob 전용 이미지.
# repo 루트를 컨텍스트로 기대함 (COPY crawler, db) — api/Dockerfile과 동일 패턴.
FROM python:3.12-slim
WORKDIR /app

RUN pip install --no-cache-dir \
    pykrx python-dotenv \
    pandas numpy sqlalchemy pymysql

COPY crawler ./crawler
COPY db ./db
COPY batch/reference ./batch/reference
COPY batch/run.sh ./run.sh
RUN chmod +x ./run.sh

CMD ["./run.sh"]
