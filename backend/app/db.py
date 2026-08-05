import datetime
from decimal import Decimal

import boto3

from app.config import settings

_table = boto3.resource("dynamodb", region_name=settings.dynamodb_region).Table(
    settings.dynamodb_table
)


def save_points(code: str, points: list[dict]) -> None:
    """분봉 포인트들을 오늘 날짜로 저장. 이미 있는 (code#date, time)은 덮어써도 값이 같아 무해."""
    if not points:
        return
    today = datetime.date.today().isoformat()
    with _table.batch_writer(overwrite_by_pkeys=["code_date", "time"]) as batch:
        for p in points:
            batch.put_item(
                Item={
                    "code_date": f"{code}#{today}",
                    "time": p["time"],
                    "price": Decimal(str(p["price"])),
                }
            )


def load_today(code: str) -> list[dict]:
    today = datetime.date.today().isoformat()
    res = _table.query(
        KeyConditionExpression="code_date = :pk",
        ExpressionAttributeValues={":pk": f"{code}#{today}"},
    )
    items = sorted(res.get("Items", []), key=lambda i: i["time"])
    return [{"time": i["time"], "price": float(i["price"])} for i in items]
