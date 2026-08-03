from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import select
from typing import List

from database import engine, get_db, Base
import models, schemas

Base.metadata.create_all(bind=engine)  # 테이블 없으면 자동 생성 (개발용)

app = FastAPI()

# Streamlit(로컬 8501)에서 호출하니 CORS 허용
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 개발단계라 전체 허용, 나중에 도메인으로 제한 추천
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/etf/trend", response_model=List[schemas.EtfPriceOut])
def get_trend(symbol: str | None = None, db: Session = Depends(get_db)):
    query = select(models.EtfPrice)
    if symbol:
        query = query.where(models.EtfPrice.symbol == symbol)
    result = db.execute(query.order_by(models.EtfPrice.date)).scalars().all()
    return result

# 데이터 수집 담당이 API로 수집한 데이터를 넣을 때 쓰는 엔드포인트
@app.post("/api/etf/prices", response_model=schemas.EtfPriceOut)
def create_price(item: schemas.EtfPriceIn, db: Session = Depends(get_db)):
    db_item = models.EtfPrice(**item.model_dump())
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item

@app.get("/health")
def health():
    return {"status": "ok"}