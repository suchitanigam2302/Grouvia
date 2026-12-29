from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field, SecretStr, StringConstraints

# Lowercase, so Asha@x.com and asha@x.com cannot become two accounts.
NormalizedEmail = Annotated[EmailStr, AfterValidator(str.lower)]


class UserCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    email: NormalizedEmail
    password: SecretStr = Field(min_length=8, max_length=128)
