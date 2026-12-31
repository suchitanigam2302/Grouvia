"""A member's own preferences and memories. Every route uses the logged-in user's ID."""

from typing import Annotated

from fastapi import APIRouter, status
from pydantic import BaseModel, Field, StringConstraints

from app.agents.preference_analyzer import analyze_preferences
from app.api.deps import DB, LLM, CurrentUser, Embeddings, UsesAI
from app.models import AgentMemory, MemberPreference
from app.schemas.preference import PreferenceInput
from app.schemas.views import MemoryView, PreferenceView
from app.services import memories, preferences

router = APIRouter(prefix="/me", tags=["me"])

MemoryText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


PreferenceList = Annotated[list[PreferenceInput], Field(max_length=50)]


class FreeText(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class MemoriesInput(BaseModel):
    contents: list[MemoryText] = Field(min_length=1, max_length=10)
    trip_id: int | None = None


class SharingInput(BaseModel):
    is_shared: bool


@router.get("/preferences", response_model=list[PreferenceView])
def list_preferences(
    db: DB, user: CurrentUser, trip_id: int | None = None
) -> list[MemberPreference]:
    """Permanent preferences, plus those of one trip when trip_id is given."""
    return preferences.list_preferences(db, user.id, trip_id)


@router.put("/preferences", response_model=list[PreferenceView])
def save_preferences(
    db: DB, user: CurrentUser, data: PreferenceList, trip_id: int | None = None
) -> list[MemberPreference]:
    """Add or update preferences. Without trip_id they are permanent."""
    for preference in data:
        preferences.save_preference(db, user.id, preference, trip_id)
    return preferences.list_preferences(db, user.id, trip_id)


@router.delete("/preferences/{preference_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_preference(db: DB, user: CurrentUser, preference_id: int) -> None:
    preferences.delete_preference(db, user.id, preference_id)


@router.post("/preferences/analyze", dependencies=[UsesAI])
def analyze(_user: CurrentUser, llm: LLM, data: FreeText) -> list[PreferenceInput]:
    """Turn free text into drafts. Nothing is saved until the member confirms them."""
    return analyze_preferences(llm, data.text)


@router.get("/memories", response_model=list[MemoryView])
def list_memories(db: DB, user: CurrentUser) -> list[AgentMemory]:
    return memories.list_memories(db, user.id)


@router.post(
    "/memories",
    status_code=status.HTTP_201_CREATED,
    response_model=list[MemoryView],
    dependencies=[UsesAI],
)
def save_memories(
    db: DB, user: CurrentUser, embedder: Embeddings, data: MemoriesInput
) -> list[AgentMemory]:
    return memories.remember(db, embedder, user.id, data.contents, data.trip_id)


@router.patch("/memories/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def share_memory(db: DB, user: CurrentUser, memory_id: int, data: SharingInput) -> None:
    memories.set_shared(db, user.id, memory_id, data.is_shared)


@router.delete("/memories/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def forget_memory(db: DB, user: CurrentUser, memory_id: int) -> None:
    memories.forget(db, user.id, memory_id)
