from pydantic import BaseModel
from datetime import date

class EtfPriceOut(BaseModel):
    date: date
    symbol: str
    price: float
    change_rate: float | None = None

    class Config:
        from_attributes = True

class EtfPriceIn(BaseModel):
    date: date
    symbol: str
    price: float
    change_rate: float | None = None