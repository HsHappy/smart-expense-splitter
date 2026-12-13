import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.money import SplitType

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


class ExpenseParticipantInput(BaseModel):
    """Participant share input for expense split allocation."""

    user_id: int = Field(gt=0)
    value: int | None = None


class ExpenseCreateRequest(BaseModel):
    """Payload for creating a new expense in a group."""

    title: str = Field(min_length=1, max_length=200)
    total_amount_kurus: int = Field(gt=0)
    paid_by_user_id: int = Field(gt=0)
    split_type: SplitType
    participants: list[ExpenseParticipantInput] = Field(min_length=1)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Expense title cannot be empty")
        return cleaned


class ExpenseUpdateRequest(BaseModel):
    """Payload for updating (reversing + replacing) an expense in a group."""

    title: str = Field(min_length=1, max_length=200)
    total_amount_kurus: int = Field(gt=0)
    paid_by_user_id: int = Field(gt=0)
    split_type: SplitType
    participants: list[ExpenseParticipantInput] = Field(min_length=1)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Expense title cannot be empty")
        return cleaned


class ExpenseSplitResponse(BaseModel):
    """Response schema for a single participant's share in an expense."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    expense_id: int
    user_id: int
    share_amount_kurus: int
    created_at: datetime


class ExpenseResponse(BaseModel):
    """Public expense response schema representing an immutable ledger entry."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    group_id: int
    paid_by_user_id: int
    created_by_user_id: int
    title: str
    total_amount_kurus: int
    currency: str = "TRY"
    split_type: str
    entry_type: str
    reverses_expense_id: int | None = None
    created_at: datetime
    splits: list[ExpenseSplitResponse] = Field(default_factory=list)
    is_reversed: bool = False


class TransferSuggestionResponse(BaseModel):
    """Bilateral transfer suggestion for debt simplification."""

    model_config = ConfigDict(from_attributes=True)

    from_user_id: int
    to_user_id: int
    amount_kurus: int


class MemberBalanceResponse(BaseModel):
    """Net balance in kuruş for an individual group member."""

    user_id: int
    net_balance_kurus: int


class GroupBalancesResponse(BaseModel):
    """Net balances, simplified debt transfers, and pending settlement count for a group."""

    members: list[MemberBalanceResponse] = Field(default_factory=list)
    simplified_transfers: list[TransferSuggestionResponse] = Field(default_factory=list)
    pending_settlements_count: int = 0


class SettlementCreateRequest(BaseModel):
    """Payload for creating a pending settlement payment."""

    to_user_id: int = Field(gt=0)
    amount_kurus: int = Field(gt=0)
    note: str | None = Field(default=None, max_length=255)

    @field_validator("note")
    @classmethod
    def clean_note(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned if cleaned else None


class SettlementResponse(BaseModel):
    """Public settlement response schema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    group_id: int
    from_user_id: int
    to_user_id: int
    amount_kurus: int
    status: str
    note: str | None = None
    created_at: datetime
    updated_at: datetime
    has_existing_pending_warning: bool = False


class ExpenseParseRequest(BaseModel):
    """Payload for natural-language expense parsing preview."""

    text: str = Field(min_length=1, max_length=2000)

    @field_validator("text")
    @classmethod
    def validate_text(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Parse text cannot be empty")
        return cleaned
