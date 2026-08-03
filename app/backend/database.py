import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# 지금은 로컬 SQLite, 나중엔 환경변수만 바꾸면 RDS(PostgreSQL)로 전환됨
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./local.db")

# SQLite는 이 옵션이 필요하고, PostgreSQL(RDS)에서는 무시됨
connect_args = {"check_same_thread": False} if "sqlite" in DATABASE_URL else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()