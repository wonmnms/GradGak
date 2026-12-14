from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """환경변수에서 읽는 앱 설정. 필드명이 그대로 환경변수 이름이 된다(대소문자 무시)."""

    model_config = SettingsConfigDict(extra="ignore")

    database_url: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/postgres"
    # 쉼표로 구분. 기본값은 Vite 개발 서버 주소
    cors_origins: str = "http://localhost:5173"

    @field_validator("database_url")
    @classmethod
    def use_psycopg2_driver(cls, value: str) -> str:
        # Neon 등 호스팅 DB가 주는 postgresql:// 주소는 SQLAlchemy 버전에 따라 psycopg(v3)로
        # 해석될 수 있다. 설치된 드라이버(psycopg2)를 명시한다.
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                return "postgresql+psycopg2://" + value[len(prefix) :]
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
