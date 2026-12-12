import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


class UserRegisterRequest(BaseModel):
    """Payload for user registration."""

    email: str = Field(min_length=3, max_length=255)
    display_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Invalid email format")
        return cleaned


class UserLoginRequest(BaseModel):
    """Payload for user login."""

    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Invalid email format")
        return cleaned


class TokenResponse(BaseModel):
    """JWT bearer token response."""

    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    """Public user response schema without password_hash."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    display_name: str
    created_at: datetime
    updated_at: datetime


class GroupCreateRequest(BaseModel):
    """Payload for creating an expense group."""

    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Group name cannot be empty")
        return cleaned


class GroupMemberResponse(BaseModel):
    """Public membership info for a group."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    group_id: int
    user_id: int
    role: str
    joined_at: datetime
    left_at: datetime | None = None


class GroupResponse(BaseModel):
    """Group details including member list."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    created_by_user_id: int
    created_at: datetime
    members: list[GroupMemberResponse] = Field(default_factory=list)


class GroupInviteCreateRequest(BaseModel):
    """Optional payload for creating a shareable group invite."""

    expires_in_days: int | None = Field(default=7, ge=1, le=365)


class GroupInviteResponse(BaseModel):
    """Shareable group invite response."""

    model_config = ConfigDict(from_attributes=True)

    code: str
    expires_at: datetime | None = None
    group_id: int
    created_at: datetime


class GroupJoinRequest(BaseModel):
    """Payload for joining a group via invite code."""

    code: str = Field(min_length=1, max_length=64)
