"""Two members approve at the same moment, in real parallel database connections."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import Group, GroupMember, ItineraryApproval, ItineraryVersion, Trip
from app.schemas.approval import ApprovalInput
from app.schemas.user import UserCreate
from app.services.approvals import decide
from app.services.users import register_user


@pytest.fixture
def committed(test_engine):
    """Data that both connections can see, so it is removed by hand afterwards."""
    with Session(test_engine) as db:
        users = [
            register_user(
                db, UserCreate(name=n, email=f"{n}@race.example.com", password="password123")
            ).id
            for n in ("a", "b")
        ]
        group = Group(name="Race", created_by=users[0])
        group.members = [GroupMember(user_id=u, role="member") for u in users]
        db.add(group)
        db.commit()
        yield db, group.id, users
        db.rollback()
        db.execute(text("TRUNCATE users CASCADE"))
        db.commit()


@pytest.mark.integration
def test_two_last_approvals_at_once_always_finalize_the_trip(test_engine, committed):
    db, group_id, users = committed
    for _ in range(10):
        trip = Trip(
            group_id=group_id,
            title="Race",
            start_date=date(2027, 1, 1),
            end_date=date(2027, 1, 2),
            status="awaiting_approval",
        )
        db.add(trip)
        db.flush()
        version = ItineraryVersion(trip_id=trip.id, version_number=1, group_score=1, total_cost=1)
        db.add(version)
        db.flush()
        db.add_all(
            ItineraryApproval(version_id=version.id, user_id=u, satisfaction_score=1) for u in users
        )
        db.commit()
        trip_id, data = trip.id, ApprovalInput(version_id=version.id, approved=True)
        barrier = Barrier(2)

        def approve(user_id, trip_id=trip_id, data=data, barrier=barrier):
            with Session(test_engine) as session:
                barrier.wait(timeout=10)
                return decide(session, trip_id, user_id, data)

        with ThreadPoolExecutor(2) as pool:
            outcomes = sorted(pool.map(approve, users))

        assert outcomes == ["finalized", "waiting"]
