import pytest

from app.domain.ledger import (
    ConfirmedSettlement,
    LedgerEntry,
    LedgerSplit,
    compute_net_balances,
)
from app.domain.money import DomainValidationError
from app.domain.simplifier import TransferSuggestion, simplify_debts


def test_cyclic_expenses_and_reversal_preserve_zero_sum_and_minimize_transfers() -> None:
    # A pays 300 for A,B,C -> B:+0-100, C:-100, A:+200
    # B pays 300 for A,B,C -> A:+100, B:+100, C:-200
    entries = [
        LedgerEntry(
            1,
            "EXPENSE",
            1,
            300,
            [LedgerSplit(1, 100), LedgerSplit(2, 100), LedgerSplit(3, 100)],
        ),
        LedgerEntry(
            2,
            "EXPENSE",
            2,
            300,
            [LedgerSplit(1, 100), LedgerSplit(2, 100), LedgerSplit(3, 100)],
        ),
        LedgerEntry(3, "EXPENSE", 1, 600, [LedgerSplit(1, 300), LedgerSplit(2, 300)]),
        LedgerEntry(4, "REVERSAL", 1, -600, [LedgerSplit(1, -300), LedgerSplit(2, -300)]),
    ]
    settlements = [ConfirmedSettlement(from_user_id=3, to_user_id=1, amount_kurus=100)]
    balances = compute_net_balances([1, 2, 3], entries, settlements)
    assert balances == {1: 0, 2: 100, 3: -100}
    assert sum(balances.values()) == 0
    assert simplify_debts(balances) == [
        TransferSuggestion(from_user_id=3, to_user_id=2, amount_kurus=100)
    ]


def test_compute_net_balances_validates_member_ids() -> None:
    with pytest.raises(DomainValidationError, match="member_ids must not be empty"):
        compute_net_balances([], [], [])

    with pytest.raises(DomainValidationError, match="Duplicate member_id"):
        compute_net_balances([1, 2, 1], [], [])

    with pytest.raises(DomainValidationError, match="positive integer"):
        compute_net_balances([1, -2], [], [])


def test_compute_net_balances_validates_entry_and_settlement_participants() -> None:
    valid_splits = [LedgerSplit(1, 100), LedgerSplit(2, 100)]
    with pytest.raises(DomainValidationError, match="Payer 99 is not in member_ids"):
        compute_net_balances([1, 2], [LedgerEntry(1, "EXPENSE", 99, 200, valid_splits)], [])

    invalid_splits = [LedgerSplit(1, 100), LedgerSplit(99, 100)]
    with pytest.raises(DomainValidationError, match="Split user 99 is not in member_ids"):
        compute_net_balances([1, 2], [LedgerEntry(1, "EXPENSE", 1, 200, invalid_splits)], [])

    with pytest.raises(DomainValidationError, match="from_user_id 99 is not in member_ids"):
        compute_net_balances(
            [1, 2],
            [],
            [ConfirmedSettlement(from_user_id=99, to_user_id=2, amount_kurus=50)],
        )

    with pytest.raises(DomainValidationError, match="to_user_id 99 is not in member_ids"):
        compute_net_balances(
            [1, 2],
            [],
            [ConfirmedSettlement(from_user_id=1, to_user_id=99, amount_kurus=50)],
        )


def test_compute_net_balances_validates_entry_internal_invariants() -> None:
    # Splits sum does not match total amount
    bad_splits = [LedgerSplit(1, 100), LedgerSplit(2, 50)]
    with pytest.raises(DomainValidationError, match="Sum of splits"):
        compute_net_balances([1, 2], [LedgerEntry(1, "EXPENSE", 1, 200, bad_splits)], [])

    # Empty splits
    with pytest.raises(DomainValidationError, match="must have at least one split"):
        compute_net_balances([1, 2], [LedgerEntry(1, "EXPENSE", 1, 0, [])], [])

    # Invalid entry type
    with pytest.raises(DomainValidationError, match="Invalid entry_type"):
        compute_net_balances(
            [1, 2],
            [LedgerEntry(1, "INVALID", 1, 100, [LedgerSplit(1, 100)])],  # type: ignore[arg-type]
            [],
        )

    # Settlement amount <= 0
    with pytest.raises(DomainValidationError, match="amount_kurus must be greater than 0"):
        compute_net_balances(
            [1, 2],
            [],
            [ConfirmedSettlement(from_user_id=1, to_user_id=2, amount_kurus=0)],
        )

    # Settlement to same user
    with pytest.raises(DomainValidationError, match="from_user_id and to_user_id must be distinct"):
        compute_net_balances(
            [1, 2],
            [],
            [ConfirmedSettlement(from_user_id=1, to_user_id=1, amount_kurus=100)],
        )


def test_simplify_debts_zero_balances_and_validation() -> None:
    assert simplify_debts({1: 0, 2: 0, 3: 0}) == []
    assert simplify_debts({}) == []

    # Non-zero sum balances must raise DomainValidationError
    with pytest.raises(DomainValidationError, match="Sum of net balances"):
        simplify_debts({1: 100, 2: -50})


def test_simplify_debts_deterministic_tie_breaking() -> None:
    # Two debtors owing the same amount, sorted deterministically by user_id ascending:
    # User 1: -100, User 2: -100
    # User 3: +200
    # Debtor sort key (-abs(amount), user_id) -> (-100, 1) before (-100, 2)
    # So user 1 pays 100 to user 3, then user 2 pays 100 to user 3.
    balances = {1: -100, 2: -100, 3: 200}
    suggestions = simplify_debts(balances)
    assert suggestions == [
        TransferSuggestion(from_user_id=1, to_user_id=3, amount_kurus=100),
        TransferSuggestion(from_user_id=2, to_user_id=3, amount_kurus=100),
    ]


def test_simplify_debts_multi_party_complex() -> None:
    # 4 participants
    # User 1: -300
    # User 2: -200
    # User 3: +250
    # User 4: +250
    balances = {1: -300, 2: -200, 3: 250, 4: 250}
    suggestions = simplify_debts(balances)
    # Debtor 1 (300) > Debtor 2 (200)
    # Creditor 3 (250) vs 4 (250) -> tie broken by user_id -> 3 first
    # 1 pays 250 to 3 (3 cleared, 1 has 50 left)
    # Next: Debtor 2 (200) > Debtor 1 (50)
    # Creditor 4 (250)
    # 2 pays 200 to 4 (2 cleared, 4 has 50 left)
    # Next: Debtor 1 (50), Creditor 4 (50)
    # 1 pays 50 to 4
    assert suggestions == [
        TransferSuggestion(from_user_id=1, to_user_id=3, amount_kurus=250),
        TransferSuggestion(from_user_id=2, to_user_id=4, amount_kurus=200),
        TransferSuggestion(from_user_id=1, to_user_id=4, amount_kurus=50),
    ]
