import json

import boto3

from app.config import settings

_bedrock = boto3.client("bedrock-runtime", region_name=settings.aws_region)


def generate_market_summary(index_snapshots: dict) -> str:
    """지수 스냅샷(dict)을 근거로 시장 요약 텍스트를 생성한다.
       index_snapshots 예: {"KOSPI": {...KIS 응답...}, "KOSDAQ": {...}}"""
    prompt = (
        "다음은 오늘 국내 주요 지수 시세 데이터다. 이를 바탕으로 "
        "3문장 이내의 한국어 시장 요약을 작성해줘. "
        "화면 카드에 이미 '시장 요약'이라는 제목이 있으니, "
        "제목(#, ** 같은 마크다운 헤더/굵게)이나 인사말 없이 본문 문장만 바로 써줘.\n\n"
        f"{json.dumps(index_snapshots, ensure_ascii=False)}"
    )

    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 400,
        "messages": [{"role": "user", "content": prompt}],
    }

    res = _bedrock.invoke_model(
        modelId=settings.bedrock_model_id,
        body=json.dumps(body),
    )
    payload = json.loads(res["body"].read())
    return payload["content"][0]["text"]
