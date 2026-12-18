from typing import Literal
from datetime import datetime
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Profile(BaseModel):
    id: UUID
    full_name: str | None = None
    email: str | None = None
    avatar_url: str | None = None
    role: str
    account_status: Literal["active", "pending", "rejected"]
    store_id: str | None = None
    created_at: datetime
    updated_at: datetime


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, max_length=120)
    avatar_url: str | None = Field(default=None, max_length=2048)

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None

    @field_validator("avatar_url")
    @classmethod
    def validate_avatar_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parsed = urlsplit(value)
        if (
            len(value) > 2048
            or parsed.scheme != "https"
            or not parsed.hostname
            or any(character.isspace() for character in value)
        ):
            raise ValueError("avatar_url must be a valid HTTPS URL or null.")
        return value

    @model_validator(mode="after")
    def require_mutable_field(self) -> "ProfileUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one profile field must be provided.")
        return self

