from typing import Annotated

from pydantic import BaseModel, StringConstraints

from app.schemas.user import NormalizedEmail


class GroupCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class GroupMemberAdd(BaseModel):
    email: NormalizedEmail
