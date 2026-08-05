# ① 파이썬 실행 환경 (가벼운 버전) 기반
FROM python:3.12-slim 

# ② .pyc 캐시파일 생성 안 함 (컨테이너는 매번 새로 빌드되니 불필요)
#    로그를 버퍼링 없이 즉시 출력 (kubectl logs로 바로 확인 가능하게)
ENV PYTHONDONTWRITEBYTECODE=1 \ 
    PYTHONUNBUFFERED=1

# ③ 컨테이너 내부 작업 폴더 지정
WORKDIR /app

# ④ 패키지 목록 먼저 복사 
COPY requirements.txt .

# ⑤ 패키지 설치 (이 단계까지 캐싱되어 재빌드 빨라짐)
RUN pip install --no-cache-dir -r requirements.txt

# ⑥ 실제 코드는 나중에 복사 (코드만 바뀌면 ⑤단계는 재실행 안 됨)
COPY app.py .

 # ⑦ "이 컨테이너는 8000번 포트로 요청을 받습니다" 표시
EXPOSE 8000

# ⑧ 컨테이너 시작 시 실행할 명령: uvicorn(웹서버)이 app.py의 app 객체를 8000번 포트에서 계속 띄워둠
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]