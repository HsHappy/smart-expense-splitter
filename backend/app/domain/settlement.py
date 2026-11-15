"""Domain settlement lifecycle and state machine."""

from enum import StrEnum

from app.domain.money import DomainValidationError


class DomainAuthorizationError(Exception):
    """Domain error raised when an actor is not authorized to perform an action."""

    pass


class SettlementStatus(StrEnum):
    """Lifecycle statuses for a peer-to-peer settlement."""

    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class SettlementAction(StrEnum):
    """Actions that trigger settlement state machine transitions."""

    CONFIRM = "CONFIRM"
    REJECT = "REJECT"
    CANCEL = "CANCEL"


def transition_settlement(
    current_status: SettlementStatus,
    action: SettlementAction,
    actor_id: int,
    from_user_id: int,
    to_user_id: int,
) -> SettlementStatus:
    """Transition a settlement status according to domain permissions and invariants.

    Rules:
    - User IDs must be strictly positive integers.
    - from_user_id and to_user_id must be distinct.
    - Only PENDING settlements can be transitioned; all other statuses are terminal.
    - CONFIRM and REJECT can only be executed by the receiver (to_user_id).
    - CANCEL can only be executed by the sender / creator (from_user_id).
    """
    if actor_id <= 0 or from_user_id <= 0 or to_user_id <= 0:
        raise DomainValidationError("user IDs must be positive integers")

    if from_user_id == to_user_id:
        raise DomainValidationError("from_user_id and to_user_id must be distinct")

    if current_status != SettlementStatus.PENDING:
        raise DomainValidationError(
            f"Cannot transition settlement from terminal status {current_status}"
        )

    if action in (SettlementAction.CONFIRM, SettlementAction.REJECT):
        if actor_id != to_user_id:
            raise DomainAuthorizationError(
                f"Only the settlement receiver ({to_user_id}) can {action.lower()} "
                f"a pending settlement, got actor {actor_id}"
            )
        if action == SettlementAction.CONFIRM:
            return SettlementStatus.CONFIRMED
        return SettlementStatus.REJECTED

    if action == SettlementAction.CANCEL:
        if actor_id != from_user_id:
            raise DomainAuthorizationError(
                f"Only the settlement sender ({from_user_id}) can cancel "
                f"a pending settlement, got actor {actor_id}"
            )
        return SettlementStatus.CANCELLED

    raise DomainValidationError(f"Unsupported settlement action: {action}")
