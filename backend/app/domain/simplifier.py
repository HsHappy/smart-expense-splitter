"""Minimum-Cash-Flow debt simplifier algorithm."""

from dataclasses import dataclass

from app.domain.money import DomainValidationError


@dataclass(frozen=True)
class TransferSuggestion:
    """A suggested peer-to-peer debt settlement payment in integer kuruş."""

    from_user_id: int
    to_user_id: int
    amount_kurus: int


def simplify_debts(net_balances: dict[int, int]) -> list[TransferSuggestion]:
    """Simplify group net balances into a minimal list of bilateral transfer suggestions.

    Uses greedy minimum cash flow algorithm with deterministic tie-breaking:
    Creditors and debtors are sorted by (-abs(amount), user_id).
    At each step, the largest debtor pays the largest creditor min(abs(debtor), creditor).
    This guarantees minimum number of transfers (at most N - 1) and exact determinism.

    Invariants enforced:
    - Zero-sum invariant: sum(net_balances.values()) == 0.
    - All transferred amounts are strictly positive (> 0).
    """
    total_balance = sum(net_balances.values())
    if total_balance != 0:
        raise DomainValidationError(f"Sum of net balances must be 0, got {total_balance} kuruş")

    debtors: dict[int, int] = {
        user_id: balance for user_id, balance in net_balances.items() if balance < 0
    }
    creditors: dict[int, int] = {
        user_id: balance for user_id, balance in net_balances.items() if balance > 0
    }

    suggestions: list[TransferSuggestion] = []

    while debtors and creditors:
        # Deterministic sorting: (-abs(amount), user_id)
        debtor_id = min(debtors.keys(), key=lambda uid: (-abs(debtors[uid]), uid))
        creditor_id = min(creditors.keys(), key=lambda uid: (-creditors[uid], uid))

        debtor_owes = abs(debtors[debtor_id])
        creditor_owed = creditors[creditor_id]

        transfer_amount = min(debtor_owes, creditor_owed)
        suggestions.append(
            TransferSuggestion(
                from_user_id=debtor_id,
                to_user_id=creditor_id,
                amount_kurus=transfer_amount,
            )
        )

        new_debtor_bal = debtors[debtor_id] + transfer_amount
        if new_debtor_bal == 0:
            del debtors[debtor_id]
        else:
            debtors[debtor_id] = new_debtor_bal

        new_creditor_bal = creditors[creditor_id] - transfer_amount
        if new_creditor_bal == 0:
            del creditors[creditor_id]
        else:
            creditors[creditor_id] = new_creditor_bal

    return suggestions
