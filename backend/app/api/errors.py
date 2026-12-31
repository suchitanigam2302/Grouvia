"""Translates business errors into HTTP responses in one place."""

import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.agents.llm import UNAVAILABLE_MESSAGE, LLMError
from app.core.limits import TooManyRequestsError
from app.graph.itinerary_graph import NoFeasibleItineraryError
from app.services.errors import (
    ConflictError,
    EmailError,
    InvalidLinkError,
    NotFoundError,
    PermissionDeniedError,
    WrongPasswordError,
)

logger = logging.getLogger(__name__)

STATUS_CODES = {
    NotFoundError: status.HTTP_404_NOT_FOUND,
    PermissionDeniedError: status.HTTP_403_FORBIDDEN,
    ConflictError: status.HTTP_409_CONFLICT,
    TooManyRequestsError: status.HTTP_429_TOO_MANY_REQUESTS,
    WrongPasswordError: status.HTTP_401_UNAUTHORIZED,
    EmailError: status.HTTP_503_SERVICE_UNAVAILABLE,
    InvalidLinkError: status.HTTP_400_BAD_REQUEST,
    NoFeasibleItineraryError: status.HTTP_409_CONFLICT,
}


def add_error_handlers(app: FastAPI) -> None:
    for error, code in STATUS_CODES.items():
        app.add_exception_handler(error, _business_error(code))
    app.add_exception_handler(LLMError, _llm_error)


def _business_error(code: int):
    def handler(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=code)

    return handler


def _llm_error(_request: Request, exc: Exception) -> JSONResponse:
    logger.error("LLM request failed: %s", exc)  # details stay on the server
    return JSONResponse(
        {"detail": UNAVAILABLE_MESSAGE},
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
    )
