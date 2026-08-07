#!/usr/bin/env python3
"""Convert an AWS Secrets Manager JSON document to a kubectl env file."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--secret-json", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--db-host", required=True)
    parser.add_argument("--db-port", required=True)
    parser.add_argument("--db-name", required=True)
    args = parser.parse_args()

    data = json.loads(args.secret_json.read_text(encoding="utf-8-sig"))

    username = data.get("username")
    password = data.get("password")

    if not username or not password:
        raise ValueError("Secrets Manager JSON에 username 또는 password가 없습니다.")

    values = {
        "DB_HOST": args.db_host,
        "DB_PORT": args.db_port,
        "DB_NAME": args.db_name,
        "DB_USER": str(username),
        # DB_PASSWORD: 코스 템플릿 관례. DB_PASS: was 앱(backend/app/config.py)이
        # pydantic-settings로 읽는 실제 필드명 — 둘 다 채워야 was가 DB에 붙는다.
        "DB_PASSWORD": str(password),
        "DB_PASS": str(password),
    }

    for key, value in values.items():
        if "\n" in value or "\r" in value:
            raise ValueError(f"{key} 값에 줄바꿈이 포함되어 있습니다.")

    args.output.write_text(
        "".join(f"{key}={value}\n" for key, value in values.items()),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
