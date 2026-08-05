"""KRX ETF 데이터 자동 수집 배치 (CronJob 진입점). 오늘 날짜 기준으로 다운로드한다."""
from datetime import datetime

from crawler.krx_etf_download import download

if __name__ == "__main__":
    download(datetime.now().strftime("%Y%m%d"))
