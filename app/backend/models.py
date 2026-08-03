from sqlalchemy import Column, Integer, String, Float, Date
from database import Base

class EtfPrice(Base):
    __tablename__ = "etf_prices"

    id = Column(Integer, primary_key=True, index=True)
    date = Column(Date, index=True)
    symbol = Column(String, index=True)   # 예: "KOSPI200", "KODEX반도체"
    price = Column(Float)
    change_rate = Column(Float, nullable=True)  # 전일 대비 등락률