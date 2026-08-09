from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # 한국투자증권(KIS) Open API
    kis_app_key: str = ""
    kis_app_secret: str = ""
    # 보조 키(선택) — 주 키가 막히면(토큰 발급 실패 등) 자동으로 이 키로 전환한다.
    kis_app_key_2: str = ""
    kis_app_secret_2: str = ""
    kis_base_url: str = "https://openapi.koreainvestment.com:9443"

    # AWS Bedrock (시장 요약 생성)
    # Haiku 4.5는 on-demand 직접 호출을 지원하지 않고 inference profile로만 호출 가능
    # (apac.* 리전 한정 프로필은 아예 없고, global 프로필만 제공됨).
    aws_region: str = "ap-southeast-1"
    bedrock_model_id: str = "global.anthropic.claude-haiku-4-5-20251001-v1:0"

    # 국내 지수 분봉 히스토리 — 김태원님의 MySQL(etf DB)에 index_history 테이블만 추가해서 공유
    db_host: str = "db"
    db_port: int = 3306
    db_name: str = "etf"
    db_user: str = "admin"
    db_pass: str = "devpass"

    # 캐시 TTL(초) — 데이터가 하루 1회 수준으로만 바뀌므로 짧게 재호출하지 않는다
    price_cache_ttl: int = 3600
    summary_cache_ttl: int = 3600

    class Config:
        env_file = ".env"


settings = Settings()

# Grafana 테스트