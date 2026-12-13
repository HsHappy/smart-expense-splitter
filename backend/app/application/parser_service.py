"""Natural-language expense parser port, draft contracts, and application service."""

from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.domain.money import SplitType
from app.infrastructure.db.models import GroupMember


class ParserAccessDeniedError(Exception):
    """Raised when an unauthorized user attempts to parse group expenses."""


@dataclass(frozen=True)
class GroupMemberRef:
    """Read-only reference to an active group member for expense parsing."""

    user_id: int
    display_name: str


class SplitParticipantDraft(BaseModel):
    """Parsed participant draft share allocation."""

    user_id: int | None = None
    display_name: str
    share_amount_kurus: int | None = None
    percentage_bps: int | None = None


class ExpenseDraft(BaseModel):
    """Non-persisted draft preview produced by natural-language expense parser."""

    title: str
    total_amount_kurus: int
    paid_by_user_id: int | None = None
    split_type: SplitType
    participants: list[SplitParticipantDraft] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    parser_source: Literal["llm", "fallback"]


class ExpenseParser(Protocol):
    """Port for natural language expense parsing adapters."""

    async def parse(
        self,
        text: str,
        members: list[GroupMemberRef],
        current_user_id: int,
    ) -> ExpenseDraft:
        """Parse natural language input into a non-persisted ExpenseDraft."""
        ...


class ParserService:
    """Application service coordinating natural language expense parsing."""

    def __init__(self, db: Session, parser: ExpenseParser) -> None:
        self.db = db
        self.parser = parser

    async def parse_expense(
        self,
        group_id: int,
        user_id: int,
        text: str,
    ) -> ExpenseDraft:
        """Parse natural language text into a validated ExpenseDraft preview.

        Invariant: Never mutates the database or persists to expenses ledger.
        """
        # Invariant: Only active group members can parse expenses
        membership = self.db.scalar(
            select(GroupMember).where(
                GroupMember.group_id == group_id,
                GroupMember.user_id == user_id,
                GroupMember.left_at.is_(None),
            )
        )
        if not membership:
            raise ParserAccessDeniedError("Not an active member of this group")

        stmt = (
            select(GroupMember)
            .options(selectinload(GroupMember.user))
            .where(GroupMember.group_id == group_id, GroupMember.left_at.is_(None))
            .order_by(GroupMember.id.asc())
        )
        members = self.db.scalars(stmt).all()
        member_refs = [
            GroupMemberRef(user_id=m.user_id, display_name=m.user.display_name) for m in members
        ]

        return await self.parser.parse(
            text=text,
            members=member_refs,
            current_user_id=user_id,
        )
