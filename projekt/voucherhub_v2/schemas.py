from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, SecretStr
from pydantic.json_schema import SkipJsonSchema

from .persistence import Partner


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    login: str = Field(min_length=1, max_length=100)
    password: SecretStr = Field(min_length=1, max_length=200)


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"]
    expires_at: datetime


class Health(BaseModel):
    status: Literal["ok"]
    database: Literal["ok"]


class PartnerProfile(BaseModel):
    id: int
    name: str
    active: bool
    markup_percent: str
    mode: Literal["MOCK", "API"]

    @classmethod
    def from_partner(cls, partner: Partner) -> Self:
        return cls(
            id=partner.id,
            name=partner.name,
            active=partner.active,
            markup_percent=f"{partner.markup_percent:.2f}",
            mode=partner.mode,
        )


class PartnerPage(BaseModel):
    items: list[PartnerProfile]
    total: int


class Sync(BaseModel):
    partner_id: int
    mode: Literal["MOCK", "API"]
    created: int
    updated: int
    withdrawn: int
    synced_at: datetime


class Error(BaseModel):
    code: str
    detail: str
    field: str | SkipJsonSchema[None] = None
