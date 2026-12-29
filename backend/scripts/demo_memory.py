"""See an agent remember a past trip. Uses Gemini and the database, then undoes everything.

From the backend folder:
    uv run python -m scripts.demo_memory
"""

import sys
from datetime import date
from uuid import uuid4

from sqlalchemy.orm import Session

from app.agents.llm import LLMError, get_embedder, get_llm
from app.agents.personal_agent import InvalidProposalError, NoFeasibleOptionError, propose_trip
from app.agents.reflection import reflect_on_trip
from app.catalogue import get_catalogue
from app.db.session import get_engine
from app.schemas.group import GroupCreate
from app.schemas.preference import PreferenceInput
from app.schemas.trip import BudgetInput, TripCreate
from app.schemas.user import UserCreate
from app.services.groups import create_group
from app.services.memories import add_memories, recall, remember
from app.services.preferences import save_preference
from app.services.trips import build_member_context, create_trip, set_budget
from app.services.users import register_user

FEEDBACK = (
    "Goa was a letdown. Baga beach was so crowded and loud that I could not relax. "
    "The best part was the early morning at a quiet beach. The boat cruise made me seasick."
)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    # Everything happens in one outer transaction, which is always rolled back.
    with get_engine().connect() as connection:
        transaction = connection.begin()
        try:
            with Session(connection, join_transaction_mode="create_savepoint") as db:
                run_demo(db)
        finally:
            transaction.rollback()
    print("\nDemo data was removed.")


def run_demo(db: Session) -> None:
    llm, embedder, catalogue = get_llm(), get_embedder(), get_catalogue()
    asha, ravi = _register(db, "Asha"), _register(db, "Ravi")
    group = create_group(db, asha, GroupCreate(name="Demo"))
    old_trip = create_trip(db, group.id, asha, _trip("Goa trip", 2026, 1))
    new_trip = create_trip(db, group.id, asha, _trip("Next holiday", 2027, 1))
    set_budget(db, new_trip.id, asha, BudgetInput(amount=20000))
    liked = PreferenceInput(category="activity", value="beach", sentiment="like", weight=4)
    save_preference(db, asha, liked)

    before = build_member_context(db, new_trip.id, asha)
    _print_proposal("Before any memory", propose_trip(llm, catalogue, before), catalogue)

    print(f"\nAsha's feedback: {FEEDBACK}\n\nMemories saved:")
    for memory in remember(db, embedder, asha, reflect_on_trip(llm, "Goa", FEEDBACK), old_trip.id):
        print(f"  - {memory.content}")

    question = "Does she enjoy boat rides?"
    print(f"\nClosest memory to '{question}':")
    print(f"  Asha's agent: {[m.content for m in recall(db, embedder, asha, [question], 1)]}")
    print(f"  Ravi's agent: {[m.content for m in recall(db, embedder, ravi, [question], 1)]}")

    after = add_memories(db, embedder, catalogue, asha, before)
    _print_proposal("With memory", propose_trip(llm, catalogue, after), catalogue)


def _register(db: Session, name: str) -> int:
    email = f"demo-{uuid4().hex}@example.com"
    return register_user(db, UserCreate(name=name, email=email, password=uuid4().hex)).id


def _trip(title: str, year: int, month: int) -> TripCreate:
    return TripCreate(title=title, start_date=date(year, month, 10), end_date=date(year, month, 13))


def _print_proposal(title, proposal, catalogue) -> None:
    names = {d.id: d.name for d in catalogue.destinations}
    activities = {a.id: a.name for d in catalogue.destinations for a in d.activities}
    print(f"\n{title}:")
    for rank, choice in enumerate(proposal.choices, start=1):
        print(f"{rank}. {names[choice.destination_id]}: {choice.reason}")
        for activity in choice.activities:
            print(f"   - {activities[activity.activity_id]}: {activity.reason}")


if __name__ == "__main__":
    try:
        main()
    except (LLMError, NoFeasibleOptionError, InvalidProposalError) as exc:
        sys.exit(f"Demo stopped: {exc}")
