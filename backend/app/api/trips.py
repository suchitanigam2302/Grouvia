import logging

from fastapi import APIRouter, BackgroundTasks, status
from pydantic import BaseModel

from app.agents.llm import Embedder, StructuredLLM
from app.agents.reflection import reflect_on_trip
from app.api.deps import DB, LLM, CurrentUser, Embeddings, SessionFactory, Sessions, UsesAI
from app.api.me import FreeText
from app.catalogue import get_catalogue
from app.core.config import get_settings
from app.models import Trip
from app.schemas.approval import ApprovalInput
from app.schemas.trip import BudgetInput, TripCreate
from app.schemas.views import ItineraryView, NegotiationView, TripMemberView, TripView
from app.services import itineraries, trips
from app.services.approvals import ApprovalOutcome, decide
from app.services.errors import ConflictError
from app.services.negotiation import begin_negotiation, choose_alternative, execute_negotiation
from app.services.negotiation_progress import get_progress

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/trips/{trip_id}", tags=["trips"])


class DecisionView(BaseModel):
    outcome: ApprovalOutcome
    negotiation_started: bool


@router.get("", response_model=TripView)
def get_trip(db: DB, user: CurrentUser, trip_id: int) -> Trip:
    return trips.get_trip(db, trip_id, user.id)


@router.put("", response_model=TripView)
def update_trip(db: DB, user: CurrentUser, trip_id: int, data: TripCreate) -> Trip:
    return trips.update_trip(db, trip_id, user.id, data)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_trip(db: DB, user: CurrentUser, trip_id: int) -> None:
    trips.delete_trip(db, trip_id, user.id)


@router.put("/budget", status_code=status.HTTP_204_NO_CONTENT)
def set_budget(db: DB, user: CurrentUser, trip_id: int, data: BudgetInput) -> None:
    trips.set_budget(db, trip_id, user.id, data)


@router.get("/budget")
def get_own_budget(db: DB, user: CurrentUser, trip_id: int) -> BudgetInput | None:
    amount = trips.get_budget(db, trip_id, user.id)
    return BudgetInput(amount=amount) if amount is not None else None


@router.get("/members")
def trip_members(db: DB, user: CurrentUser, trip_id: int) -> list[TripMemberView]:
    """What the group may see about each member's wishes for this trip."""
    return trips.list_trip_members(db, trip_id, user.id)


@router.post("/negotiation", status_code=status.HTTP_202_ACCEPTED, dependencies=[UsesAI])
def start_negotiation(
    db: DB,
    user: CurrentUser,
    trip_id: int,
    llm: LLM,
    embedder: Embeddings,
    sessions: Sessions,
    background: BackgroundTasks,
) -> NegotiationView:
    """Start in the background and answer at once. Follow the progress with GET."""
    begin_negotiation(db, trip_id, user.id)
    background.add_task(_negotiate, sessions, llm, embedder, trip_id, user.id)
    return get_progress(db, trip_id, user.id)


@router.get("/negotiation")
def negotiation_progress(db: DB, user: CurrentUser, trip_id: int) -> NegotiationView:
    return get_progress(db, trip_id, user.id)


@router.post(
    "/alternatives/{plan_index}", status_code=status.HTTP_201_CREATED, dependencies=[UsesAI]
)
def choose_plan(
    db: DB, user: CurrentUser, trip_id: int, llm: LLM, plan_index: int
) -> ItineraryView:
    """After a negotiation without consensus: turn one of its plans into an itinerary."""
    choose_alternative(db, llm, get_catalogue(), trip_id, user.id, plan_index)
    return itineraries.get_itinerary_view(db, trip_id, user.id)


@router.get("/itinerary")
def get_itinerary(db: DB, user: CurrentUser, trip_id: int) -> ItineraryView:
    return itineraries.get_itinerary_view(db, trip_id, user.id)


@router.post("/itinerary/decision", dependencies=[UsesAI])
def decide_on_itinerary(
    db: DB,
    user: CurrentUser,
    trip_id: int,
    data: ApprovalInput,
    llm: LLM,
    embedder: Embeddings,
    sessions: Sessions,
    background: BackgroundTasks,
) -> DecisionView:
    """Approve or request changes. When everyone has answered, changes start a new negotiation."""
    outcome = decide(db, trip_id, user.id, data)
    started = False
    if outcome is ApprovalOutcome.CHANGES_NEEDED:
        try:
            begin_negotiation(db, trip_id, user.id)
            background.add_task(_negotiate, sessions, llm, embedder, trip_id, user.id)
            started = True
        except ConflictError as exc:
            # For example, a new member has no budget yet. The decision itself is saved.
            logger.info("Trip %s was not renegotiated: %s", trip_id, exc)
    return DecisionView(outcome=outcome, negotiation_started=started)


@router.post("/reflection", dependencies=[UsesAI])
def reflect(db: DB, user: CurrentUser, trip_id: int, llm: LLM, data: FreeText) -> list[str]:
    """Turn feedback about a finalized trip into draft memories. Save them with /me/memories."""
    destination = itineraries.finalized_destination(db, get_catalogue(), trip_id, user.id)
    return reflect_on_trip(llm, destination, data.text)


def _negotiate(
    sessions: SessionFactory,
    llm: StructuredLLM,
    embedder: Embedder,
    trip_id: int,
    requester_id: int,
) -> None:
    settings = get_settings()
    try:
        with sessions() as db:
            execute_negotiation(
                db,
                llm,
                embedder,
                get_catalogue(),
                trip_id,
                requester_id,
                settings.max_negotiation_rounds,
                settings.max_parallel_agents,
            )
    except Exception:
        # The failure is already saved for the members. Nobody is waiting for this function.
        logger.exception("Negotiation of trip %s failed", trip_id)
