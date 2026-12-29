"""Application settings, loaded from environment variables or the root .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

# backend/app/core/config.py -> three folders up from this file's folder is the repo root
ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_ENV_FILE, extra="ignore")

    # No defaults for credentials: a missing value must fail loudly, not silently.
    postgres_user: str
    postgres_password: SecretStr = Field(min_length=1)
    postgres_db: str
    postgres_host: str = "localhost"
    postgres_port: int = 5433

    # Signs login tokens. Anyone who knows it can log in as any user.
    jwt_secret: SecretStr = Field(min_length=32)
    access_token_hours: int = Field(default=12, ge=1, le=168)

    # Optional, so the database and most tests work without a key.
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    # Limits simultaneous Gemini calls, so large groups stay within the rate limit.
    max_parallel_agents: int = Field(default=3, ge=1, le=20)
    max_negotiation_rounds: int = Field(default=3, ge=1, le=10)

    @property
    def database_url(self) -> URL:
        # URL.create escapes special characters in the password for us.
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    """Read settings once and reuse the same object."""
    return Settings()
