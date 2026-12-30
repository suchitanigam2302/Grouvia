import re
import time
from datetime import date
from types import SimpleNamespace
from zlib import crc32

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from app.models.preference import EMBEDDING_DIMENSIONS
from app.schemas.preference import PreferenceInput
from app.schemas.proposal import ActivityChoice, DestinationChoice
from app.schemas.trip import MemberContext


class FakeLLM:
    """Returns prepared answers in order and records the prompts it received."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []

    def generate(self, system, prompt, output_type):
        self.prompts.append(prompt)
        return output_type.model_validate(self.answers.pop(0))


class FakeEmbedder:
    """Texts that share words get similar vectors. Enough to test search without Gemini."""

    def embed_documents(self, texts):
        return [self._embed(text) for text in texts]

    embed_queries = embed_documents

    def _embed(self, text):
        vector = [0.0] * EMBEDDING_DIMENSIONS
        for word in re.findall(r"\w+", text.lower()):
            vector[crc32(word.encode()) % EMBEDDING_DIMENSIONS] += 1.0
        return vector


def pref(category, value, sentiment="like", hard=False, weight=3) -> PreferenceInput:
    return PreferenceInput(
        category=category, value=value, sentiment=sentiment, is_hard=hard, weight=weight
    )


def member(*preferences, budget=20000, days=4) -> MemberContext:
    return MemberContext(
        start_date=date(2027, 1, 1),
        end_date=date(2027, 1, days),
        budget=budget,
        preferences=list(preferences),
    )


def choice(destination_id, *activity_ids) -> DestinationChoice:
    return DestinationChoice(
        destination_id=destination_id,
        reason="Because",
        activities=[
            ActivityChoice(activity_id=i, reason="Because", flexible=True) for i in activity_ids
        ],
    )


class FakeGoogle:
    """Signs ID tokens like Google does, with a key that only the tests know."""

    CLIENT_ID = "test-client.apps.googleusercontent.com"

    def __init__(self):
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def get_signing_key_from_jwt(self, token):
        jwt.get_unverified_header(token)  # fails for text that is not a token, like the real one
        return SimpleNamespace(key=self.key.public_key())

    def token(self, email, key=None, **changes):
        claims = {
            "iss": "https://accounts.google.com",
            "aud": self.CLIENT_ID,
            "sub": f"google-{email}",
            "email": email,
            "email_verified": True,
            "name": "Asha G",
            "exp": time.time() + 600,
        }
        return jwt.encode(claims | changes, key or self.key, algorithm="RS256")
