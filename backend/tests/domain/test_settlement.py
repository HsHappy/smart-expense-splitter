import pytest

from app.domain.money import DomainValidationError
from app.domain.settlement import (
    DomainAuthorizationError,
    SettlementAction,
    SettlementStatus,
    transition_settlement,
)


def test_only_receiver_can_confirm_or_reject_pending_settlement() -> None:
    assert (
        transition_settlement(SettlementStatus.PENDING, SettlementAction.CONFIRM, 2, 1, 2)
        == SettlementStatus.CONFIRMED
    )
    assert (
        transition_settlement(SettlementStatus.PENDING, SettlementAction.REJECT, 2, 1, 2)
        == SettlementStatus.REJECTED
    )
    with pytest.raises(DomainAuthorizationError, match="receiver"):
        transition_settlement(SettlementStatus.PENDING, SettlementAction.CONFIRM, 1, 1, 2)
    with pytest.raises(DomainAuthorizationError, match="receiver"):
        transition_settlement(SettlementStatus.PENDING, SettlementAction.REJECT, 1, 1, 2)
    with pytest.raises(DomainAuthorizationError, match="receiver"):
        transition_settlement(SettlementStatus.PENDING, SettlementAction.CONFIRM, 99, 1, 2)


def test_only_sender_can_cancel_pending_settlement_and_confirmed_is_terminal() -> None:
    assert (
        transition_settlement(SettlementStatus.PENDING, SettlementAction.CANCEL, 1, 1, 2)
        == SettlementStatus.CANCELLED
    )
    with pytest.raises(DomainAuthorizationError, match="sender"):
        transition_settlement(SettlementStatus.PENDING, SettlementAction.CANCEL, 2, 1, 2)
    with pytest.raises(DomainAuthorizationError, match="sender"):
        transition_settlement(SettlementStatus.PENDING, SettlementAction.CANCEL, 99, 1, 2)

    # Terminal states reject any action with DomainValidationError
    for terminal_status in [
        SettlementStatus.CONFIRMED,
        SettlementStatus.REJECTED,
        SettlementStatus.CANCELLED,
    ]:
        for action in [
            SettlementAction.CONFIRM,
            SettlementAction.REJECT,
            SettlementAction.CANCEL,
        ]:
            with pytest.raises(DomainValidationError, match="terminal"):
                transition_settlement(terminal_status, action, 2, 1, 2)


def test_transition_settlement_validates_identities() -> None:
    with pytest.raises(DomainValidationError, match="distinct"):
        transition_settlement(SettlementStatus.PENDING, SettlementAction.CONFIRM, 1, 1, 1)

    with pytest.raises(DomainValidationError, match="positive integer"):
        transition_settlement(SettlementStatus.PENDING, SettlementAction.CONFIRM, -1, 1, 2)


def test_transition_settlement_unsupported_action() -> None:
    with pytest.raises(DomainValidationError, match="Unsupported settlement action"):
        # Cast/pass unknown action to verify defensive validation
        transition_settlement(
            SettlementStatus.PENDING,
            "UNKNOWN_ACTION",  # type: ignore[arg-type]
            2,
            1,
            2,
        )
