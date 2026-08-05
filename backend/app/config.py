from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # 한국투자증권(KIS) Open API
    kis_app_key: str = ""
    kis_app_secret: str = ""
    kis_base_url: str = "https://openapi.koreainvestment.com:9443"

    # AWS Bedrock (시장 요약 생성)
    aws_region: str = "ap-northeast-2"
    bedrock_model_id: str = "anthropic.claude-3-5-sonnet-20241022-v2:0"

    # 캐시 TTL(초) — 데이터가 하루 1회 수준으로만 바뀌므로 짧게 재호출하지 않는다
    price_cache_ttl: int = 3600
    summary_cache_ttl: int = 3600

    class Config:
        env_file = ".env"


settings = Settings()
