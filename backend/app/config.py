from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # 한국투자증권(KIS) Open API
    kis_app_key: str = ""
    kis_app_secret: str = ""
    # 예비 키 — 1차 키가 401/403(한도·인증 문제)이면 자동으로 전환
    kis_app_key_2: str = ""
    kis_app_secret_2: str = ""
    kis_base_url: str = "https://openapi.koreainvestment.com:9443"

    # AWS Bedrock (시장 요약 생성)
    # cross-region inference profile(apac.*)은 ap-northeast-3 등 계정 정책상 막힌 리전으로도
    # 라우팅되어 AccessDenied가 남 -> 단일 리전에서 on-demand 지원되는 모델을 직접 지정.
    aws_region: str = "ap-southeast-1"
    bedrock_model_id: str = "anthropic.claude-3-5-sonnet-20240620-v1:0"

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
