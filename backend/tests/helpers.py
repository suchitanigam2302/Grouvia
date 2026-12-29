import re
from datetime import date
from zlib import crc32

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
