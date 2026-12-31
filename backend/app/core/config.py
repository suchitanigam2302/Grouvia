"""Application settings, loaded from environment variables or the root .env file."""

import logging
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, make_url

# backend/app/core/config.py -> three folders up from this file's folder is the repo root
ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"

logger = logging.getLogger("uvicorn.error")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_ENV_FILE, extra="ignore", env_ignore_empty=True)

    # Hosting providers give one address with everything in it. It replaces the parts below.
    postgres_url: SecretStr | None = None
    postgres_user: str | None = None
    postgres_password: SecretStr | None = Field(default=None, min_length=1)
    postgres_db: str | None = None
    postgres_host: str = "localhost"
    postgres_port: int = 5433

    # Signs login tokens. Anyone who knows it can log in as any user.
    jwt_secret: SecretStr = Field(min_length=32)
    access_token_hours: int = Field(default=12, ge=1, le=168)

    # Links in emails start with this address. It never comes from the request, which can be faked.
    # Render sets the second name by itself.
    app_url: str = Field(
        default="http://localhost:5174",
        validation_alias=AliasChoices("app_url", "render_external_url"),
    )
    # Optional: without it, the Google button is hidden. The ID is public, not a secret.
    google_client_id: str | None = None
    # Optional: without a host, "Forgot password?" is hidden.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None

    # Optional, so the database and most tests work without a key.
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    # Limits simultaneous Gemini calls, so large groups stay within the rate limit.
    max_parallel_agents: int = Field(default=3, ge=1, le=20)
    max_negotiation_rounds: int = Field(default=3, ge=1, le=10)

    @field_validator("google_client_id")
    @classmethod
    def only_a_client_id(cls, value: str | None) -> str | None:
        """The login page receives this value, so a client secret must never pass."""
        if value is None or value.endswith(".apps.googleusercontent.com"):
            return value
        logger.warning(
            "GOOGLE_CLIENT_ID is ignored: it must end with .apps.googleusercontent.com. "
            "Do not use the client secret."
        )
        return None

    @model_validator(mode="after")
    def database_is_complete(self) -> Self:
        # A missing value must fail loudly at startup, not silently later.
        parts = (self.postgres_user, self.postgres_password, self.postgres_db)
        if self.postgres_url is None and None in parts:
            raise ValueError(
                "Set POSTGRES_USER, POSTGRES_PASSWORD and POSTGRES_DB, or only POSTGRES_URL"
            )
        return self

    @model_validator(mode="after")
    def email_needs_a_sender(self) -> Self:
        if self.smtp_host and not self.smtp_from:
            raise ValueError("Set SMTP_FROM when SMTP_HOST is set")
        return self

    @property
    def database_url(self) -> URL:
        if self.postgres_url is not None:
            url = make_url(self.postgres_url.get_secret_value())
            return url.set(drivername="postgresql+psycopg")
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
