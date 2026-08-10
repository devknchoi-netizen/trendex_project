import datetime

import pymysql

from app.config import settings


def _connect():
    conn = pymysql.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_pass,
        database=settings.db_name,
        charset="utf8mb4",
        autocommit=True,
    )
    conn.cursor().execute(
        """
        CREATE TABLE IF NOT EXISTS index_history (
            code  VARCHAR(20) NOT NULL,
            date  DATE NOT NULL,
            time  VARCHAR(5) NOT NULL,
            price DECIMAL(12, 4) NOT NULL,
            PRIMARY KEY (code, date, time)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )
    return conn


def save_points(code: str, points: list[dict]) -> None:
    """분봉 포인트들을 오늘 날짜로 저장. 이미 있는 (code, date, time)은 무시."""
    if not points:
        return
    today = datetime.date.today().isoformat()
    conn = _connect()
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT IGNORE INTO index_history (code, date, time, price) VALUES (%s, %s, %s, %s)",
            [(code, today, p["time"], p["price"]) for p in points],
        )
    conn.close()


def load_today(code: str) -> list[dict]:
    today = datetime.date.today().isoformat()
    conn = _connect()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT time, price FROM index_history WHERE code=%s AND date=%s ORDER BY time",
            (code, today),
        )
        rows = cur.fetchall()
    conn.close()
    return [{"time": t, "price": float(p)} for t, p in rows]
