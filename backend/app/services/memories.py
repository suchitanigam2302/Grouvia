"""An agent's long-term memory. Every private query is limited to one owner."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.llm import Embedder
from app.catalogue import Catalogue
from app.models import AgentMemory, AgentProfile, GroupMember
from app.schemas.trip import MemberContext
from app.services.errors import NotFoundError
from app.services.groups import require_membership
from app.services.trips import get_trip

RECALL_LIMIT = 5


def remember(
    db: Session,
    embedder: Embedder,
    user_id: int,
    contents: list[str],
    source_trip_id: int | None = None,
) -> list[AgentMemory]:
    """Store new memories. Texts the agent already remembers are skipped."""
    profile_id = _profile_id(db, user_id)
    if source_trip_id is not None:
        get_trip(db, source_trip_id, user_id)

    known = {m.content.casefold() for m in list_memories(db, user_id)}
    new_texts = []
    for text in (content.strip() for content in contents):
        if text and text.casefold() not in known:
            known.add(text.casefold())
            new_texts.append(text)

    memories = [
        AgentMemory(
            agent_profile_id=profile_id,
            source_trip_id=source_trip_id,
            content=text,
            embedding=vector,
        )
        for text, vector in zip(new_texts, embedder.embed_documents(new_texts), strict=True)
    ]
    db.add_all(memories)
    db.commit()
    return memories


def recall(
    db: Session,
    embedder: Embedder,
    user_id: int,
    queries: list[str],
    limit: int = RECALL_LIMIT,
) -> list[AgentMemory]:
    """Find this member's memories closest in meaning to any of the queries."""
    if not queries:
        return []
    distances = [
        AgentMemory.embedding.cosine_distance(vector) for vector in embedder.embed_queries(queries)
    ]
    # With several queries, a memory is ranked by its best match.
    best_distance = func.least(*distances) if len(distances) > 1 else distances[0]
    query = _own_memories(user_id).order_by(best_distance, AgentMemory.id).limit(limit)
    return list(db.scalars(query))


def add_memories(
    db: Session, embedder: Embedder, catalogue: Catalogue, user_id: int, context: MemberContext
) -> MemberContext:
    """Give a member's context the memories that matter for planning."""
    if not list_memories(db, user_id):
        return context  # nothing to search, so skip the embedding request
    # Ask about each possible destination, plus everything the member cares about.
    queries = [f"Experience in {d.name}, {d.state}" for d in catalogue.destinations]
    queries += [f"{p.sentiment}s {p.category}: {p.value}" for p in context.preferences]
    found = recall(db, embedder, user_id, queries)
    return context.model_copy(update={"memories": [m.content for m in found]})


def list_memories(db: Session, user_id: int) -> list[AgentMemory]:
    return list(db.scalars(_own_memories(user_id).order_by(AgentMemory.id)))


def set_shared(db: Session, user_id: int, memory_id: int, shared: bool) -> None:
    """Only the owner decides whether their groups can see a memory."""
    _get_own_memory(db, user_id, memory_id).is_shared = shared
    db.commit()


def forget(db: Session, user_id: int, memory_id: int) -> None:
    db.delete(_get_own_memory(db, user_id, memory_id))
    db.commit()


def list_shared_memories(
    db: Session, group_id: int, requester_id: int
) -> list[tuple[AgentMemory, int]]:
    """Shared memories with their owner's user ID. Only the group may see them."""
    require_membership(db, group_id, requester_id)
    query = (
        select(AgentMemory, AgentProfile.user_id)
        .join(AgentProfile)
        .join(GroupMember, GroupMember.user_id == AgentProfile.user_id)
        .where(GroupMember.group_id == group_id, AgentMemory.is_shared)
        .order_by(AgentMemory.id)
    )
    return [(memory, owner_id) for memory, owner_id in db.execute(query)]


def _own_memories(user_id: int):
    """The single place that enforces isolation for private memories."""
    return select(AgentMemory).join(AgentProfile).where(AgentProfile.user_id == user_id)


def _get_own_memory(db: Session, user_id: int, memory_id: int) -> AgentMemory:
    memory = db.scalar(_own_memories(user_id).where(AgentMemory.id == memory_id))
    if memory is None:
        raise NotFoundError("Memory not found")
    return memory


def _profile_id(db: Session, user_id: int) -> int:
    profile_id = db.scalar(select(AgentProfile.id).where(AgentProfile.user_id == user_id))
    if profile_id is None:
        raise NotFoundError("User not found")
    return profile_id
