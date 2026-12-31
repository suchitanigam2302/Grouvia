"""Dependencies shared by the routes. Tests replace them with fakes."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.agents.llm import Embedder, StructuredLLM, get_embedder, get_llm
from app.core.config import get_settings
from app.core.email import Mailer, get_mailer
from app.core.google import get_google_keys
from app.core.limits import AI_REQUESTS
from app.core.security import read_access_token
from app.db.session import get_db, get_engine
from app.models import User

SessionFactory = Callable[[], AbstractContextManager[Session]]

# Reads "Authorization: Bearer <token>" and adds the Authorize button to /docs
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")  # relative, so it also works under /api


def get_session_factory() -> SessionFactory:
    """Background work needs its own session: the request's session closes too early."""
    return lambda: Session(get_engine())


def get_current_user(
    db: Annotated[Session, Depends(get_db)], token: Annotated[str, Depends(oauth2_scheme)]
) -> User:
    owner = read_access_token(token, get_settings().jwt_secret.get_secret_value())
    user = db.get(User, owner.user_id) if owner else None
    if user is None or user.session_version != owner.version:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Please log in again",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


DB = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
LLM = Annotated[StructuredLLM, Depends(get_llm)]
Embeddings = Annotated[Embedder, Depends(get_embedder)]
Mail = Annotated[Mailer | None, Depends(get_mailer)]
GoogleKeys = Annotated[jwt.PyJWKClient, Depends(get_google_keys)]
Sessions = Annotated[SessionFactory, Depends(get_session_factory)]


def limit_ai(user: CurrentUser) -> None:
    AI_REQUESTS.use(user.id)


UsesAI = Depends(limit_ai)
