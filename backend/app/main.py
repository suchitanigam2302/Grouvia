"""FastAPI entry point."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api import auth, groups, health, invitations, me, trips
from app.api.errors import add_error_handlers
from app.catalogue import Catalogue, get_catalogue
from app.core.config import get_settings
from app.db.session import get_engine
from app.services.negotiation import recover_interrupted_negotiations

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    get_settings()  # stop immediately if a required setting is missing
    try:
        with Session(get_engine()) as db:
            count = recover_interrupted_negotiations(db)
        if count:
            logger.warning("Marked %s interrupted negotiations as failed", count)
    except SQLAlchemyError:
        # Keep running, so /health/db can report the problem.
        logger.exception("Could not check for interrupted negotiations")
    yield


app = FastAPI(title="TravelSync AI", version="0.1.0", lifespan=lifespan)
add_error_handlers(app)
for module in (health, auth, groups, invitations, me, trips):
    app.include_router(module.router)


@app.get("/catalogue", tags=["catalogue"])
def catalogue() -> Catalogue:
    """Names, costs and details for the IDs that other responses use."""
    return get_catalogue()
