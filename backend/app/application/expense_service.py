"""Application service managing immutable expense ledger, reversals, edits, and balances."""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.schemas import ExpenseParticipantInput, MemberBalanceResponse
from app.application.group_service import (
    GroupNotFoundError,
    compute_group_balances,
    lock_group_for_update,
)
from app.domain.money import (
    DomainValidationError,
    SplitParticipantInput,
    SplitType,
    allocate_splits,
)
from app.domain.simplifier import TransferSuggestion, simplify_debts
from app.infrastructure.db.models import Expense, ExpenseSplit, GroupMember, Settlement


class ExpenseNotFoundError(Exception):
    """Raised when a requested expense does not exist in the specified group."""


class ExpenseAccessDeniedError(Exception):
    """Raised when an unauthorized user attempts to access, reverse, or edit an expense."""


class ExpenseAlreadyReversedError(Exception):
    """Raised when an expense that has already been reversed is targeted for reversal or edit."""


class ExpenseCannotReverseReversalError(Exception):
    """Raised when an attempt is made to reverse or edit an existing REVERSAL entry."""


class InvalidSplitError(Exception):
    """Raised when split participants or allocated amounts violate domain invariants."""


def ensure_active_group_member(db: Session, group_id: int, user_id: int) -> GroupMember:
    """Ensure the user is currently an active member of the group, raising 403 on denial."""
    membership = db.scalar(
        select(GroupMember).where(
            GroupMember.group_id == group_id,
            GroupMember.user_id == user_id,
            GroupMember.left_at.is_(None),
        )
    )
    if not membership:
        raise ExpenseAccessDeniedError("Not an active member of this group")
    return membership


def get_active_member_ids(db: Session, group_id: int) -> set[int]:
    """Return the set of user IDs who are active members of the group."""
    members = db.scalars(
        select(GroupMember.user_id).where(
            GroupMember.group_id == group_id,
            GroupMember.left_at.is_(None),
        )
    ).all()
    return set(members)


class ExpenseService:
    """Service implementing immutable expense ledger, reversals, edits, and net balances."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_expense(
        self,
        group_id: int,
        creator_id: int,
        title: str,
        total_amount_kurus: int,
        paid_by_user_id: int,
        split_type: SplitType,
        participants: list[ExpenseParticipantInput],
    ) -> Expense:
        """Create a new expense entry with deterministic split allocation."""
        ensure_active_group_member(self.db, group_id, creator_id)
        group = lock_group_for_update(self.db, group_id)
        if not group:
            raise GroupNotFoundError("Group not found")

        active_ids = get_active_member_ids(self.db, group_id)
        if paid_by_user_id not in active_ids:
            raise InvalidSplitError(
                f"Payer {paid_by_user_id} is not an active member of this group"
            )

        for p in participants:
            if p.user_id not in active_ids:
                raise InvalidSplitError(
                    f"Participant {p.user_id} is not an active member of this group"
                )

        split_inputs = [
            SplitParticipantInput(user_id=p.user_id, value=p.value) for p in participants
        ]
        try:
            allocated = allocate_splits(total_amount_kurus, split_type, split_inputs)
        except DomainValidationError as err:
            raise InvalidSplitError(str(err)) from err

        expense = Expense(
            group_id=group_id,
            paid_by_user_id=paid_by_user_id,
            created_by_user_id=creator_id,
            title=title,
            total_amount_kurus=total_amount_kurus,
            currency="TRY",
            split_type=split_type.value,
            entry_type="EXPENSE",
            reverses_expense_id=None,
        )
        self.db.add(expense)
        self.db.flush()

        for s in allocated:
            split = ExpenseSplit(
                expense_id=expense.id,
                user_id=s.user_id,
                share_amount_kurus=s.share_amount_kurus,
            )
            self.db.add(split)

        self.db.commit()

        stmt = select(Expense).options(selectinload(Expense.splits)).where(Expense.id == expense.id)
        return self.db.scalars(stmt).one()

    def list_expenses(self, group_id: int, user_id: int) -> list[tuple[Expense, bool]]:
        """List all chronological ledger entries for a group with is_reversed status."""
        ensure_active_group_member(self.db, group_id, user_id)

        stmt = (
            select(Expense)
            .options(selectinload(Expense.splits))
            .where(Expense.group_id == group_id)
            .order_by(Expense.created_at.asc(), Expense.id.asc())
        )
        expenses = list(self.db.scalars(stmt).all())
        reversed_ids = {
            e.reverses_expense_id for e in expenses if e.reverses_expense_id is not None
        }
        return [(e, e.id in reversed_ids) for e in expenses]

    def reverse_expense(self, group_id: int, expense_id: int, user_id: int) -> Expense:
        """Create a negating REVERSAL entry for an existing expense in the immutable ledger."""
        ensure_active_group_member(self.db, group_id, user_id)
        group = lock_group_for_update(self.db, group_id)
        if not group:
            raise GroupNotFoundError("Group not found")

        target = self.db.scalar(
            select(Expense)
            .options(selectinload(Expense.splits))
            .where(Expense.id == expense_id, Expense.group_id == group_id)
            .with_for_update()
        )
        if not target:
            raise ExpenseNotFoundError("Expense not found")

        # Authorization: creator, payer, or group owner
        if user_id not in (
            target.created_by_user_id,
            target.paid_by_user_id,
            group.created_by_user_id,
        ):
            raise ExpenseAccessDeniedError(
                "Only the expense creator, payer, or group owner can reverse this expense"
            )

        if target.entry_type == "REVERSAL":
            raise ExpenseCannotReverseReversalError("Cannot reverse a reversal entry")

        existing_reversal = self.db.scalar(
            select(Expense).where(
                Expense.reverses_expense_id == target.id,
                Expense.group_id == group_id,
            )
        )
        if existing_reversal is not None:
            raise ExpenseAlreadyReversedError("Expense has already been reversed")

        reversal = Expense(
            group_id=group_id,
            paid_by_user_id=target.paid_by_user_id,
            created_by_user_id=user_id,
            title=f"Reversal: {target.title}"[:200],
            total_amount_kurus=-abs(target.total_amount_kurus),
            currency=target.currency,
            split_type=target.split_type,
            entry_type="REVERSAL",
            reverses_expense_id=target.id,
        )
        self.db.add(reversal)
        self.db.flush()

        for s in target.splits:
            split = ExpenseSplit(
                expense_id=reversal.id,
                user_id=s.user_id,
                share_amount_kurus=-abs(s.share_amount_kurus),
            )
            self.db.add(split)

        try:
            self.db.commit()
        except IntegrityError as err:
            self.db.rollback()
            raise ExpenseAlreadyReversedError("Expense has already been reversed") from err

        stmt = (
            select(Expense).options(selectinload(Expense.splits)).where(Expense.id == reversal.id)
        )
        return self.db.scalars(stmt).one()

    def update_expense(
        self,
        group_id: int,
        expense_id: int,
        user_id: int,
        title: str,
        total_amount_kurus: int,
        paid_by_user_id: int,
        split_type: SplitType,
        participants: list[ExpenseParticipantInput],
    ) -> Expense:
        """Atomically reverse the original expense and create a replacement expense."""
        ensure_active_group_member(self.db, group_id, user_id)
        group = lock_group_for_update(self.db, group_id)
        if not group:
            raise GroupNotFoundError("Group not found")

        target = self.db.scalar(
            select(Expense)
            .options(selectinload(Expense.splits))
            .where(Expense.id == expense_id, Expense.group_id == group_id)
            .with_for_update()
        )
        if not target:
            raise ExpenseNotFoundError("Expense not found")

        # Authorization: creator, payer, or group owner
        if user_id not in (
            target.created_by_user_id,
            target.paid_by_user_id,
            group.created_by_user_id,
        ):
            raise ExpenseAccessDeniedError(
                "Only the expense creator, payer, or group owner can edit this expense"
            )

        if target.entry_type == "REVERSAL":
            raise ExpenseCannotReverseReversalError("Cannot edit a reversal entry")

        existing_reversal = self.db.scalar(
            select(Expense).where(
                Expense.reverses_expense_id == target.id,
                Expense.group_id == group_id,
            )
        )
        if existing_reversal is not None:
            raise ExpenseAlreadyReversedError("Expense has already been reversed")

        active_ids = get_active_member_ids(self.db, group_id)
        if paid_by_user_id not in active_ids:
            raise InvalidSplitError(
                f"Payer {paid_by_user_id} is not an active member of this group"
            )

        for p in participants:
            if p.user_id not in active_ids:
                raise InvalidSplitError(
                    f"Participant {p.user_id} is not an active member of this group"
                )

        split_inputs = [
            SplitParticipantInput(user_id=p.user_id, value=p.value) for p in participants
        ]
        try:
            allocated = allocate_splits(total_amount_kurus, split_type, split_inputs)
        except DomainValidationError as err:
            raise InvalidSplitError(str(err)) from err

        # 1. Insert reversal entry for original expense
        reversal = Expense(
            group_id=group_id,
            paid_by_user_id=target.paid_by_user_id,
            created_by_user_id=user_id,
            title=f"Reversal: {target.title}"[:200],
            total_amount_kurus=-abs(target.total_amount_kurus),
            currency=target.currency,
            split_type=target.split_type,
            entry_type="REVERSAL",
            reverses_expense_id=target.id,
        )
        self.db.add(reversal)
        self.db.flush()

        for s in target.splits:
            split = ExpenseSplit(
                expense_id=reversal.id,
                user_id=s.user_id,
                share_amount_kurus=-abs(s.share_amount_kurus),
            )
            self.db.add(split)

        # 2. Insert new replacement expense
        new_expense = Expense(
            group_id=group_id,
            paid_by_user_id=paid_by_user_id,
            created_by_user_id=user_id,
            title=title,
            total_amount_kurus=total_amount_kurus,
            currency="TRY",
            split_type=split_type.value,
            entry_type="EXPENSE",
            reverses_expense_id=None,
        )
        self.db.add(new_expense)
        self.db.flush()

        for alloc in allocated:
            new_split = ExpenseSplit(
                expense_id=new_expense.id,
                user_id=alloc.user_id,
                share_amount_kurus=alloc.share_amount_kurus,
            )
            self.db.add(new_split)

        try:
            self.db.commit()
        except IntegrityError as err:
            self.db.rollback()
            raise ExpenseAlreadyReversedError("Expense has already been reversed") from err

        stmt = (
            select(Expense)
            .options(selectinload(Expense.splits))
            .where(Expense.id == new_expense.id)
        )
        return self.db.scalars(stmt).one()

    def get_group_balances(
        self, group_id: int, user_id: int
    ) -> tuple[list[MemberBalanceResponse], list[TransferSuggestion], int]:
        """Compute net balances, minimum cash-flow simplified transfers, and pending settlements."""
        ensure_active_group_member(self.db, group_id, user_id)

        balances = compute_group_balances(self.db, group_id)

        active_members = self.db.scalars(
            select(GroupMember)
            .where(GroupMember.group_id == group_id, GroupMember.left_at.is_(None))
            .order_by(GroupMember.user_id.asc())
        ).all()

        member_balances = [
            MemberBalanceResponse(user_id=m.user_id, net_balance_kurus=balances.get(m.user_id, 0))
            for m in active_members
        ]

        simplified_transfers = simplify_debts(balances)

        pending_settlements_count = (
            self.db.scalar(
                select(func.count(Settlement.id)).where(
                    Settlement.group_id == group_id,
                    Settlement.status == "PENDING",
                )
            )
            or 0
        )

        return member_balances, simplified_transfers, pending_settlements_count
