"""Application service managing peer-to-peer settlement payments and transitions."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.group_service import GroupNotFoundError, lock_group_for_update
from app.domain.money import DomainValidationError
from app.domain.settlement import (
    DomainAuthorizationError,
    SettlementAction,
    SettlementStatus,
    transition_settlement,
)
from app.infrastructure.db.models import Group, GroupMember, Settlement


class SettlementNotFoundError(Exception):
    """Raised when a requested settlement does not exist in the specified group."""


class SettlementAccessDeniedError(Exception):
    """Raised when an unauthorized user attempts to view, create, or transition a settlement."""


class InvalidSettlementError(Exception):
    """Raised when settlement parameters violate business rules or invariants."""


class SettlementStateConflictError(Exception):
    """Raised when an invalid transition is attempted on a terminal settlement."""


def ensure_active_group_member(db: Session, group_id: int, user_id: int) -> GroupMember:
    """Ensure the user is currently an active member of the group, raising on denial."""
    membership = db.scalar(
        select(GroupMember).where(
            GroupMember.group_id == group_id,
            GroupMember.user_id == user_id,
            GroupMember.left_at.is_(None),
        )
    )
    if not membership:
        raise SettlementAccessDeniedError("Not an active member of this group")
    return membership


class SettlementService:
    """Service handling settlement creation, listing, and state transitions."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_settlement(
        self,
        group_id: int,
        from_user_id: int,
        to_user_id: int,
        amount_kurus: int,
        note: str | None = None,
    ) -> tuple[Settlement, bool]:
        """Create a new PENDING settlement between active group members.

        Checks for existing pending settlements between the same pair to return
        an overlap warning flag.
        """
        ensure_active_group_member(self.db, group_id, from_user_id)
        group = lock_group_for_update(self.db, group_id)
        if not group:
            raise GroupNotFoundError("Group not found")

        if from_user_id == to_user_id:
            raise InvalidSettlementError("Sender and receiver must be distinct users")

        if amount_kurus <= 0:
            raise InvalidSettlementError("amount_kurus must be greater than 0")

        target_membership = self.db.scalar(
            select(GroupMember).where(
                GroupMember.group_id == group_id,
                GroupMember.user_id == to_user_id,
                GroupMember.left_at.is_(None),
            )
        )
        if not target_membership:
            raise InvalidSettlementError(
                f"Target user {to_user_id} is not an active member of this group"
            )

        existing_pending = self.db.scalar(
            select(Settlement.id)
            .where(
                Settlement.group_id == group_id,
                Settlement.from_user_id == from_user_id,
                Settlement.to_user_id == to_user_id,
                Settlement.status == SettlementStatus.PENDING.value,
            )
            .limit(1)
        )
        has_existing_pending_warning = existing_pending is not None

        settlement = Settlement(
            group_id=group_id,
            from_user_id=from_user_id,
            to_user_id=to_user_id,
            amount_kurus=amount_kurus,
            status=SettlementStatus.PENDING.value,
            note=note,
        )
        self.db.add(settlement)
        self.db.commit()
        self.db.refresh(settlement)

        return settlement, has_existing_pending_warning

    def list_settlements(self, group_id: int, user_id: int) -> list[tuple[Settlement, bool]]:
        """List all settlements for a group with has_existing_pending_warning indicator."""
        ensure_active_group_member(self.db, group_id, user_id)

        group = self.db.scalar(select(Group.id).where(Group.id == group_id))
        if not group:
            raise GroupNotFoundError("Group not found")

        stmt = (
            select(Settlement)
            .where(Settlement.group_id == group_id)
            .order_by(Settlement.created_at.asc(), Settlement.id.asc())
        )
        settlements = list(self.db.scalars(stmt).all())

        pending_counts: dict[tuple[int, int], int] = {}
        for s in settlements:
            if s.status == SettlementStatus.PENDING.value:
                pair = (s.from_user_id, s.to_user_id)
                pending_counts[pair] = pending_counts.get(pair, 0) + 1

        results: list[tuple[Settlement, bool]] = []
        for s in settlements:
            if s.status == SettlementStatus.PENDING.value:
                warning = pending_counts.get((s.from_user_id, s.to_user_id), 0) > 1
            else:
                warning = False
            results.append((s, warning))

        return results

    def transition(
        self,
        group_id: int,
        settlement_id: int,
        actor_id: int,
        action: SettlementAction,
    ) -> Settlement:
        """Execute a state machine transition on a settlement row with group-level locking."""
        ensure_active_group_member(self.db, group_id, actor_id)
        group = lock_group_for_update(self.db, group_id)
        if not group:
            raise GroupNotFoundError("Group not found")

        settlement = self.db.scalar(
            select(Settlement)
            .where(Settlement.id == settlement_id, Settlement.group_id == group_id)
            .with_for_update()
        )
        if not settlement:
            raise SettlementNotFoundError("Settlement not found")

        try:
            new_status = transition_settlement(
                current_status=SettlementStatus(settlement.status),
                action=action,
                actor_id=actor_id,
                from_user_id=settlement.from_user_id,
                to_user_id=settlement.to_user_id,
            )
        except DomainAuthorizationError as err:
            raise SettlementAccessDeniedError(str(err)) from err
        except DomainValidationError as err:
            raise SettlementStateConflictError(str(err)) from err

        settlement.status = new_status.value
        self.db.commit()
        self.db.refresh(settlement)
        return settlement

    def confirm_settlement(self, group_id: int, settlement_id: int, actor_id: int) -> Settlement:
        """Confirm a pending settlement payment. Only the receiver may confirm."""
        return self.transition(
            group_id=group_id,
            settlement_id=settlement_id,
            actor_id=actor_id,
            action=SettlementAction.CONFIRM,
        )

    def reject_settlement(self, group_id: int, settlement_id: int, actor_id: int) -> Settlement:
        """Reject a pending settlement payment. Only the receiver may reject."""
        return self.transition(
            group_id=group_id,
            settlement_id=settlement_id,
            actor_id=actor_id,
            action=SettlementAction.REJECT,
        )

    def cancel_settlement(self, group_id: int, settlement_id: int, actor_id: int) -> Settlement:
        """Cancel a pending settlement payment. Only the sender may cancel."""
        return self.transition(
            group_id=group_id,
            settlement_id=settlement_id,
            actor_id=actor_id,
            action=SettlementAction.CANCEL,
        )
