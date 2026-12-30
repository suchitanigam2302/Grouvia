from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field, SecretStr, StringConstraints

# Lowercase, so Asha@x.com and asha@x.com cannot become two accounts.
NormalizedEmail = Annotated[EmailStr, AfterValidator(str.lower)]
NewPassword = Annotated[SecretStr, Field(min_length=8, max_length=128)]


class UserCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    email: NormalizedEmail
    password: NewPassword


class GoogleLogin(BaseModel):
    credential: str = Field(min_length=1, max_length=4096)
    # Needed once, to connect Google to an account that already has a password
    password: SecretStr | None = Field(default=None, max_length=128)


class ForgotPassword(BaseModel):
    email: NormalizedEmail


class ResetPassword(BaseModel):
    token: str = Field(min_length=1, max_length=2048)
    password: NewPassword
