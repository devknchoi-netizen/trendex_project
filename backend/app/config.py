from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://trendex:trendex@db:5432/trendex"

    class Config:
        env_file = ".env"


settings = Settings()
