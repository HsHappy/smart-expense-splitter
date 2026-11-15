"""Application service managing groups, memberships, shareable invites, and leave balance checks."""

import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.domain.ledger import (
    ConfirmedSettlement,
    LedgerEntry,
    LedgerSplit,
    compute_net_balances,
)
from app.infrastructure.db.models import Expense, Group, GroupInvite, GroupMember, Settlement


class GroupNotFoundError(Exception):
    """Raised when a requested group does not exist."""


class GroupAccessDeniedError(Exception):
    """Raised when an unauthorized or non-active member attempts to access a group."""


class InviteNotFoundError(Exception):
    """Raised when an invite code cannot be found."""


class InviteExpiredError(Exception):
    """Raised when an invite code has expired."""


class NonZeroBalanceError(Exception):
    """Raised when a member attempts to leave a group with non-zero net balance."""


def lock_group_for_update(db: Session, group_id: int) -> Group | None:
    """Acquire a row-level exclusive lock on the Group row (SELECT ... FOR UPDATE).

    Serializes concurrent leave operations, expense creations, and settlement
    confirmations against balance calculation and state changes.
    """
    return db.scalar(select(Group).where(Group.id == group_id).with_for_update())


def compute_group_balances(db: Session, group_id: int) -> dict[int, int]:
    """Compute net balance in kuruş for all members of a group."""
    all_members = db.scalars(select(GroupMember).where(GroupMember.group_id == group_id)).all()
    member_ids = [m.user_id for m in all_members]
    if not member_ids:
        return {}

    expenses = db.scalars(
        select(Expense).options(selectinload(Expense.splits)).where(Expense.group_id == group_id)
    ).all()

    settlements = db.scalars(
        select(Settlement).where(
            Settlement.group_id == group_id,
            Settlement.status == "CONFIRMED",
        )
    ).all()

    if not expenses and not settlements:
        return {m: 0 for m in member_ids}

    entries: list[LedgerEntry] = []
    for exp in expenses:
        is_reversal = exp.entry_type == "REVERSAL"
        total = -abs(exp.total_amount_kurus) if is_reversal else exp.total_amount_kurus
        splits = [
            LedgerSplit(
                user_id=s.user_id,
                share_amount_kurus=-abs(s.share_amount_kurus)
                if is_reversal
                else s.share_amount_kurus,
            )
            for s in exp.splits
        ]
        entries.append(
            LedgerEntry(
                expense_id=exp.id,
                entry_type="REVERSAL" if is_reversal else "EXPENSE",
                paid_by_user_id=exp.paid_by_user_id,
                total_amount_kurus=total,
                splits=splits,
            )
        )

    confirmed = [
        ConfirmedSettlement(
            from_user_id=s.from_user_id,
            to_user_id=s.to_user_id,
            amount_kurus=s.amount_kurus,
        )
        for s in settlements
    ]

    extra_ids: set[int] = set()
    for e in entries:
        extra_ids.add(e.paid_by_user_id)
        for sp in e.splits:
            extra_ids.add(sp.user_id)
    for cs in confirmed:
        extra_ids.add(cs.from_user_id)
        extra_ids.add(cs.to_user_id)

    all_unique_ids = list(
        dict.fromkeys(member_ids + [uid for uid in extra_ids if uid not in member_ids])
    )

    return compute_net_balances(all_unique_ids, entries, confirmed)


class GroupService:
    """Service handling group lifecycle, invites, and membership."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_group(self, name: str, creator_id: int) -> Group:
        """Create a new group and add creator as active member."""
        group = Group(
            name=name,
            created_by_user_id=creator_id,
        )
        member = GroupMember(
            group=group,
            user_id=creator_id,
            role="OWNER",
        )
        self.db.add(group)
        self.db.add(member)
        self.db.commit()

        stmt = select(Group).options(selectinload(Group.members)).where(Group.id == group.id)
        return self.db.scalars(stmt).one()

    def list_user_groups(self, user_id: int) -> list[Group]:
        """List all groups where the user is currently an active member."""
        stmt = (
            select(Group)
            .join(GroupMember, GroupMember.group_id == Group.id)
            .options(selectinload(Group.members))
            .where(
                GroupMember.user_id == user_id,
                GroupMember.left_at.is_(None),
            )
            .order_by(Group.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def get_group_for_member(self, group_id: int, user_id: int) -> Group:
        """Fetch group details for an active member, guarding against IDOR."""
        membership = self.db.scalar(
            select(GroupMember).where(
                GroupMember.group_id == group_id,
                GroupMember.user_id == user_id,
                GroupMember.left_at.is_(None),
            )
        )
        if not membership:
            raise GroupAccessDeniedError("Not an active member of this group")

        stmt = select(Group).options(selectinload(Group.members)).where(Group.id == group_id)
        group = self.db.scalars(stmt).one_or_none()
        if not group:
            raise GroupNotFoundError("Group not found")
        return group

    def create_invite(
        self, group_id: int, creator_id: int, expires_in_days: int | None = 7
    ) -> GroupInvite:
        """Generate a random URL-safe invite code for an active group member."""
        membership = self.db.scalar(
            select(GroupMember).where(
                GroupMember.group_id == group_id,
                GroupMember.user_id == creator_id,
                GroupMember.left_at.is_(None),
            )
        )
        if not membership:
            raise GroupAccessDeniedError("Not an active member of this group")

        code = secrets.token_urlsafe(8)
        expires_at = (
            datetime.now(UTC) + timedelta(days=expires_in_days)
            if expires_in_days is not None
            else None
        )
        invite = GroupInvite(
            group_id=group_id,
            code=code,
            created_by_user_id=creator_id,
            expires_at=expires_at,
        )
        self.db.add(invite)
        self.db.commit()
        self.db.refresh(invite)
        return invite

    def join_group(self, code: str, user_id: int) -> Group:
        """Join a group using an invite code idempotently."""
        invite = self.db.scalar(select(GroupInvite).where(GroupInvite.code == code))
        if not invite:
            raise InviteNotFoundError("Invite code not found")

        if invite.expires_at is not None:
            now = datetime.now(UTC)
            expiry = (
                invite.expires_at
                if invite.expires_at.tzinfo is not None
                else invite.expires_at.replace(tzinfo=UTC)
            )
            if expiry < now:
                raise InviteExpiredError("Invite code has expired")

        membership = self.db.scalar(
            select(GroupMember).where(
                GroupMember.group_id == invite.group_id,
                GroupMember.user_id == user_id,
            )
        )
        if membership is not None:
            if membership.left_at is not None:
                # Re-activate member who previously left
                membership.left_at = None
                self.db.commit()
            # If already active member, idempotent success
        else:
            new_member = GroupMember(
                group_id=invite.group_id,
                user_id=user_id,
                role="MEMBER",
            )
            self.db.add(new_member)
            self.db.commit()

        stmt = select(Group).options(selectinload(Group.members)).where(Group.id == invite.group_id)
        group = self.db.scalars(stmt).one_or_none()
        if not group:
            raise GroupNotFoundError("Group not found")
        return group

    def leave_group(self, group_id: int, user_id: int) -> None:
        """Allow an active member to leave only if their net balance is zero.

        Locks the group row via SELECT ... FOR UPDATE to ensure no concurrent
        expense or settlement operations alter member balances during the check.
        """
        group = lock_group_for_update(self.db, group_id)
        if not group:
            raise GroupNotFoundError("Group not found")

        membership = self.db.scalar(
            select(GroupMember).where(
                GroupMember.group_id == group_id,
                GroupMember.user_id == user_id,
                GroupMember.left_at.is_(None),
            )
        )
        if not membership:
            raise GroupAccessDeniedError("Not an active member of this group")

        balance = self.get_member_balance(group_id, user_id)
        if balance != 0:
            self.db.rollback()
            raise NonZeroBalanceError(f"Cannot leave group with non-zero balance ({balance} kuruş)")

        membership.left_at = datetime.now(UTC)
        self.db.commit()

    def get_member_balance(self, group_id: int, user_id: int) -> int:
        """Compute the net balance in kuruş for a group member."""
        all_members = self.db.scalars(
            select(GroupMember).where(GroupMember.group_id == group_id)
        ).all()
        member_ids = [m.user_id for m in all_members]
        if user_id not in member_ids:
            raise GroupAccessDeniedError("User is not a member of this group")

        balances = compute_group_balances(self.db, group_id)
        return balances.get(user_id, 0)
