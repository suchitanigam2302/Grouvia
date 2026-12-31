"""The real server with a scripted AI, for the browser tests in frontend/e2e.

It uses its own database, which it empties at every start. No Gemini key is needed.
"""

import json
import os
import re
import time
from pathlib import Path

import uvicorn
from alembic import command
from sqlalchemy import create_engine, text

from app.agents.llm import get_embedder, get_llm
from app.agents.preference_analyzer import ExtractedPreferences
from app.agents.reflection import Reflection
from app.core.config import get_settings
from app.core.email import get_mailer
from app.core.google import get_google_keys
from app.main import app
from app.schemas.itinerary import ItineraryDraft
from app.schemas.plan import PlanDrafts, ReviewDraft
from app.schemas.proposal import ProposalDraft
from app.web import create_site
from tests.conftest import alembic_config
from tests.helpers import FakeEmbedder, FakeGoogle

DATABASE = "travelsync_e2e"
PORT = 8020
STATIC_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist"
WORDS = {
    "beach": ("activity", "beach"),
    "nature": ("activity", "nature"),
    "fort": ("activity", "heritage"),
    "vegetarian": ("food", "vegetarian"),
}
BOAT = re.compile("boat|cruise|ferry|coracle", re.IGNORECASE)


class ScriptedLLM:
    """Follows simple rules, so the same test always has the same result."""

    def generate(self, system, prompt, output_type):
        time.sleep(0.2)  # long enough for the browser to show progress
        return output_type.model_validate(self._answer(prompt, output_type))

    def _answer(self, prompt, output_type):
        if output_type is ExtractedPreferences:
            found = [WORDS[word] for word in WORDS if word in prompt]
            rest = {"sentiment": "like", "weight": 3, "is_hard": False}
            return {"preferences": [{"category": c, "value": v} | rest for c, v in found]}
        if output_type is Reflection:
            return {"memories": [re.search("<feedback>\n(.*)\n", prompt)[1]]}
        if output_type is ProposalDraft:
            options = json.loads(prompt.split("Options:\n")[1])
            activity = {"activity_id": options[0]["activities"][0]["activity_id"]}
            choice = {"destination_id": options[0]["destination_id"], "reason": "Nice"}
            return {
                "choices": [choice | {"activities": [activity | {"reason": "", "flexible": True}]}]
            }
        data = json.loads(prompt)
        if output_type is PlanDrafts:
            return {"plans": [data["suggestions"][0] | {"compromise": "Something for everyone."}]}
        if output_type is ReviewDraft:
            memories = [m for m in data["member"]["memories"] if BOAT.search(m)]
            boats = [a for p in data["plans"] for a in p["activities"] if BOAT.search(a["name"])]
            objections = [
                {"memory": m, "activity_id": a["activity_id"]} for m in memories for a in boats
            ]
            return {"objections": objections[:10], "requests": [], "gives_up": []}
        assert output_type is ItineraryDraft
        return {
            "items": [
                {"day_number": day, "activity_id": a["activity_id"], "start_time": "09:00"}
                for day, a in enumerate(data["activities"], start=1)
            ]
        }


def create_empty_database() -> None:
    url = get_settings().database_url
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        # FORCE closes connections of a test server that was stopped the hard way.
        connection.execute(text(f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {DATABASE}"))
    admin.dispose()
    engine = create_engine(url.set(database=DATABASE))
    with engine.connect() as connection:
        command.upgrade(alembic_config(connection), "head")
    engine.dispose()


def add_fake_google_and_email() -> None:
    """The browser test reads the emails and Google tokens from two extra addresses."""
    google, emails = FakeGoogle(), []
    app.dependency_overrides |= {
        get_google_keys: lambda: google,
        get_mailer: lambda: lambda to, _subject, text: emails.append({"to": to, "text": text}),
    }
    app.add_api_route("/test/emails", lambda: emails)
    app.add_api_route("/test/google-token", lambda email: google.token(email))


if __name__ == "__main__":
    create_empty_database()
    # The full address, so no other setting can lead the tests to a real database.
    url = get_settings().database_url.set(database=DATABASE)
    os.environ["POSTGRES_URL"] = url.render_as_string(hide_password=False)
    os.environ["APP_URL"] = f"http://127.0.0.1:{PORT}"
    os.environ["GOOGLE_CLIENT_ID"] = FakeGoogle.CLIENT_ID
    get_settings.cache_clear()
    app.dependency_overrides |= {get_llm: ScriptedLLM, get_embedder: FakeEmbedder}
    add_fake_google_and_email()
    uvicorn.run(create_site(STATIC_DIR), port=PORT, log_level="warning")
