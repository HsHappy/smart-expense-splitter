from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application runtime settings loaded from environment or defaults."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "development"
    port: int = 8000
    allowed_origins: str = "http://localhost:5173,http://localhost:3000"

    secret_key: str = "dev-insecure-secret-key-change-in-production-min-32-chars"
    jwt_secret_key: str | None = None
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    postgres_user: str = "postgres"
    postgres_password: str = "postgres"
    postgres_db: str = "smart_expense_splitter"
    postgres_host: str = "db"
    postgres_port: int = 5432
    database_url: str = "postgresql+psycopg://postgres:postgres@db:5432/smart_expense_splitter"

    llm_provider: str = "fallback"
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = ""
    llm_timeout_seconds: float = 10.0

    @property
    def effective_jwt_secret_key(self) -> str:
        """Return jwt_secret_key if set, otherwise fallback to secret_key."""
        return self.jwt_secret_key if self.jwt_secret_key else self.secret_key


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings singleton."""
    return Settings()
