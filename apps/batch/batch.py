"""KRX ETF 데이터 자동 수집 배치 (CronJob 진입점). 오늘 날짜 기준으로 다운로드한 뒤 DB에 적재한다."""
from datetime import datetime

from crawler.krx_etf_download import download
from db.load_etf import main as load_to_db

if __name__ == "__main__":
    today = datetime.now().strftime("%Y%m%d")
    download(today)
    load_to_db()