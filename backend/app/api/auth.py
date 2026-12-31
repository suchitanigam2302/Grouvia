from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import DB, CurrentUser, GoogleKeys, Mail, Sessions
from app.core.config import get_settings
from app.core.google import GoogleUnavailableError, read_google_token
from app.core.limits import FAILED_LOGINS, REGISTRATIONS
from app.core.security import create_access_token
from app.models import User
from app.schemas.user import ForgotPassword, GoogleLogin, ResetPassword, UserCreate
from app.schemas.views import LoginOptions, TokenView, UserView
from app.services.password_reset import reset_password, send_reset_link
from app.services.users import authenticate, log_in_with_google, register_user

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserView)
def register(db: DB, data: UserCreate) -> User:
    REGISTRATIONS.use("site")
    return register_user(db, data)


@router.post("/login")
def login(db: DB, form: Annotated[OAuth2PasswordRequestForm, Depends()]) -> TokenView:
    """The OAuth2 form calls the field "username". Send the email address in it."""
    email = form.username.strip().lower()
    FAILED_LOGINS.check(email)
    user = authenticate(db, email, form.password)
    if user is None:
        FAILED_LOGINS.add(email)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    return _token_for(user)


@router.get("/options")
def options(mailer: Mail) -> LoginOptions:
    return LoginOptions(
        google_client_id=get_settings().google_client_id, password_reset=mailer is not None
    )


@router.post("/google")
def google(db: DB, keys: GoogleKeys, data: GoogleLogin) -> TokenView:
    """Log in or register with the ID token from Google's button."""
    client_id = get_settings().google_client_id
    if client_id is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Google login is not set up")
    try:
        account = read_google_token(data.credential, client_id, keys)
    except GoogleUnavailableError as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Google cannot be reached. Try again."
        ) from exc
    if account is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google login failed. Try again.")
    password = data.password.get_secret_value() if data.password else None
    return _token_for(log_in_with_google(db, account, password))


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(
    data: ForgotPassword, mailer: Mail, sessions: Sessions, background: BackgroundTasks
) -> None:
    """Gives the same answer for unknown emails, so nobody can find out who is registered."""
    if mailer is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Password reset is not set up")
    background.add_task(send_reset_link, sessions, mailer, get_settings(), data.email)


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def new_password(db: DB, data: ResetPassword) -> None:
    secret = get_settings().jwt_secret.get_secret_value()
    reset_password(db, data.token, data.password.get_secret_value(), secret)


def _token_for(user: User) -> TokenView:
    settings = get_settings()
    token = create_access_token(
        user.id,
        user.session_version,
        settings.jwt_secret.get_secret_value(),
        timedelta(hours=settings.access_token_hours),
    )
    return TokenView(access_token=token)


@router.get("/me", response_model=UserView)
def me(user: CurrentUser) -> User:
    return user
