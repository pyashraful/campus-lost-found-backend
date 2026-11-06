from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    database_url: str = (
        "postgresql+psycopg://lostfound:lostfound_secret@localhost:5432/lostfound"
    )
    test_database_url: str = (
        "postgresql+psycopg://lostfound:lostfound_secret@localhost:5432/lostfound_test"
    )
    secret_key: str = "change-this-development-secret"
    access_token_expire_minutes: int = Field(default=60, gt=0)
    upload_dir: str = "uploads"
    max_upload_mb: int = Field(default=5, gt=0)
    cors_origins: list[str] = Field(default_factory=list)
    admin_email: str = "admin@example.com"
    admin_password: str = "ChangeMe123"
    admin_name: str = "Campus Administrator"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
