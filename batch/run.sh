#!/bin/sh
set -eu

# 서버는 UTC로 돈다. KRX 거래일은 KST 기준이라 +9시간 보정해서 오늘 날짜를 구한다
# (tzdata 없이도 되는 상대offset 방식 — Asia/Seoul 이름 조회가 필요 없음).
DATE="$(date -u -d '+9 hours' +%Y%m%d)"
echo "[batch] ${DATE} KRX 크롤링 시작"

python -m crawler.krx_etf_download "${DATE}"

# 상품검색.csv는 pykrx가 지원하지 않는 분류 참조 파일 — 거의 안 바뀌므로
# 이미지에 미리 구워둔 사본을 그대로 오늘 날짜 폴더에 복사해서 쓴다.
mkdir -p "data/${DATE}"
cp "batch/reference/상품검색.csv" "data/${DATE}/상품검색.csv"

echo "[batch] RDS 적재 시작"
python -m db.load_etf

echo "[batch] 완료 (${DATE})"
