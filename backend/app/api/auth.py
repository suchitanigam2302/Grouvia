from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import DB, CurrentUser
from app.core.config import get_settings
from app.core.security import create_access_token
from app.models import User
from app.schemas.user import UserCreate
from app.schemas.views import TokenView, UserView
from app.services.users import authenticate, register_user

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserView)
def register(db: DB, data: UserCreate) -> User:
    return register_user(db, data)


@router.post("/login")
def login(db: DB, form: Annotated[OAuth2PasswordRequestForm, Depends()]) -> TokenView:
    """The OAuth2 form calls the field "username". Send the email address in it."""
    user = authenticate(db, form.username, form.password)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    settings = get_settings()
    token = create_access_token(
        user.id,
        settings.jwt_secret.get_secret_value(),
        timedelta(hours=settings.access_token_hours),
    )
    return TokenView(access_token=token)


@router.get("/me", response_model=UserView)
def me(user: CurrentUser) -> User:
    return user
