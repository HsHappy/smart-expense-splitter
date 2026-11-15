"""Immutable domain ledger for tracking expenses, reversals, and settlements."""

from dataclasses import dataclass
from typing import Literal

from app.domain.money import DomainValidationError


@dataclass(frozen=True)
class LedgerSplit:
    """Share of an expense or reversal attributed to a specific participant in kuruş."""

    user_id: int
    share_amount_kurus: int


@dataclass(frozen=True)
class LedgerEntry:
    """A financial transaction entry (expense or reversal) recording who paid and the splits."""

    expense_id: int
    entry_type: Literal["EXPENSE", "REVERSAL"]
    paid_by_user_id: int
    total_amount_kurus: int
    splits: list[LedgerSplit]


@dataclass(frozen=True)
class ConfirmedSettlement:
    """A confirmed peer-to-peer settlement payment between group members."""

    from_user_id: int
    to_user_id: int
    amount_kurus: int


def compute_net_balances(
    member_ids: list[int],
    entries: list[LedgerEntry],
    confirmed_settlements: list[ConfirmedSettlement],
) -> dict[int, int]:
    """Compute net balance for each group member in integer kuruş.

    Positive balance indicates a net creditor (the group/members owe them money).
    Negative balance indicates a net debtor (they owe money to others).
    Zero balance indicates fully settled.

    Invariants enforced:
    - member_ids must be non-empty, unique, and strictly positive integers.
    - All entry payers and split participants must be valid group members.
    - All settlement participants must be valid group members and distinct.
    - Settlement amounts must be strictly positive (> 0).
    - Entry splits must sum to entry total_amount_kurus.
    - Zero-sum invariant: sum(net_balances.values()) == 0.
    """
    if not member_ids:
        raise DomainValidationError("member_ids must not be empty")

    seen_members: set[int] = set()
    for m in member_ids:
        if m <= 0:
            raise DomainValidationError(f"member_id must be a positive integer, got {m}")
        if m in seen_members:
            raise DomainValidationError(f"Duplicate member_id in member_ids: {m}")
        seen_members.add(m)

    member_set = frozenset(seen_members)
    net_balances: dict[int, int] = {m: 0 for m in member_ids}

    for entry in entries:
        if entry.entry_type not in ("EXPENSE", "REVERSAL"):
            raise DomainValidationError(f"Invalid entry_type: {entry.entry_type}")

        if entry.paid_by_user_id not in member_set:
            raise DomainValidationError(
                f"Payer {entry.paid_by_user_id} is not in member_ids {sorted(member_set)}"
            )

        if not entry.splits:
            raise DomainValidationError(
                f"Ledger entry {entry.expense_id} must have at least one split"
            )

        splits_sum = sum(s.share_amount_kurus for s in entry.splits)
        if splits_sum != entry.total_amount_kurus:
            raise DomainValidationError(
                f"Sum of splits ({splits_sum}) does not match entry "
                f"total_amount_kurus ({entry.total_amount_kurus}) for entry {entry.expense_id}"
            )

        for split in entry.splits:
            if split.user_id not in member_set:
                raise DomainValidationError(
                    f"Split user {split.user_id} is not in member_ids {sorted(member_set)}"
                )

        net_balances[entry.paid_by_user_id] += entry.total_amount_kurus
        for split in entry.splits:
            net_balances[split.user_id] -= split.share_amount_kurus

    for settlement in confirmed_settlements:
        if settlement.amount_kurus <= 0:
            raise DomainValidationError(
                f"amount_kurus must be greater than 0, got {settlement.amount_kurus}"
            )

        if settlement.from_user_id == settlement.to_user_id:
            raise DomainValidationError(
                f"from_user_id and to_user_id must be distinct, got {settlement.from_user_id}"
            )

        if settlement.from_user_id not in member_set:
            raise DomainValidationError(
                f"Settlement from_user_id {settlement.from_user_id} is not in member_ids"
            )

        if settlement.to_user_id not in member_set:
            raise DomainValidationError(
                f"Settlement to_user_id {settlement.to_user_id} is not in member_ids"
            )

        net_balances[settlement.from_user_id] += settlement.amount_kurus
        net_balances[settlement.to_user_id] -= settlement.amount_kurus

    total_sum = sum(net_balances.values())
    if total_sum != 0:
        raise DomainValidationError(
            f"Zero-sum invariant violated: net balances sum to {total_sum} kuruş"
        )

    return net_balances
