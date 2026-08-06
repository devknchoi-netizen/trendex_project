FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY batch.py .
COPY crawler ./crawler
COPY db ./db

# was/web과 다른 점: EXPOSE도 없고 HEALTHCHECK도 없습니다.
# 이 컨테이너는 "떠 있는 서버"가 아니라 "실행하고 끝나는 프로그램"이기 때문입니다.
CMD ["python", "batch.py"]