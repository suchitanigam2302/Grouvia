import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in ("USER", "PASSWORD", "DB", "HOST", "PORT", "URL"):
        monkeypatch.delenv(f"POSTGRES_{name}", raising=False)
    monkeypatch.delenv("JWT_SECRET", raising=False)


def make_settings(**values) -> Settings:
    # _env_file=None: ignore the developer's real .env so the test is repeatable.
    return Settings(_env_file=None, **({"jwt_secret": "x" * 32} | values))


def test_missing_credentials_are_rejected():
    with pytest.raises(ValidationError):
        make_settings()


def test_empty_password_is_rejected():
    with pytest.raises(ValidationError):
        make_settings(postgres_user="u", postgres_password="", postgres_db="d")


def test_email_settings_need_a_sender():
    with pytest.raises(ValidationError, match="SMTP_FROM"):
        make_settings(postgres_user="u", postgres_password="p", postgres_db="d", smtp_host="mail")


def test_a_google_client_secret_is_never_used_as_the_public_id(caplog):
    values = {"postgres_user": "u", "postgres_password": "p", "postgres_db": "d"}
    client_id = "123-abc.apps.googleusercontent.com"

    assert make_settings(**values, google_client_id=client_id).google_client_id == client_id
    assert make_settings(**values, google_client_id="GOCSPX-secret").google_client_id is None
    assert "GOOGLE_CLIENT_ID is ignored" in caplog.text
    assert "GOCSPX" not in caplog.text


def test_special_characters_in_password_are_escaped():
    settings = make_settings(postgres_user="u", postgres_password="p@ss/word", postgres_db="d")

    url = settings.database_url.render_as_string(hide_password=False)

    assert url == "postgresql+psycopg://u:p%40ss%2Fword@localhost:5433/d"


def test_one_address_from_a_provider_is_enough():
    settings = make_settings(postgres_url="postgres://u:p@db.example/app?sslmode=require")

    url = settings.database_url
    assert url.render_as_string(False) == (
        "postgresql+psycopg://u:p@db.example/app?sslmode=require"
    )
    assert "u:p" not in repr(settings)


def test_render_provides_the_website_address(monkeypatch):
    values = {"postgres_user": "u", "postgres_password": "p", "postgres_db": "d"}
    monkeypatch.delenv("APP_URL", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://grouvia.onrender.com")
    assert make_settings(**values).app_url == "https://grouvia.onrender.com"

    monkeypatch.setenv("APP_URL", "https://grouvia.example")
    assert make_settings(**values).app_url == "https://grouvia.example"


def test_password_is_hidden_when_settings_are_printed():
    settings = make_settings(postgres_user="u", postgres_password="topsecret", postgres_db="d")

    assert "topsecret" not in repr(settings)
