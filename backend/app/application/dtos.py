"""Application layer Data Transfer Objects (DTOs).

Pure Python data structures ensuring strict architectural decoupling between
the API layer (FastAPI/Pydantic schemas) and the application/domain layers.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ExpenseParticipantInputDTO:
    """Participant share input for expense split allocation at the application layer."""

    user_id: int
    value: int | None = None


@dataclass(frozen=True)
class MemberBalanceDTO:
    """Net balance in kuruş for an individual member at the application layer."""

    user_id: int
    net_balance_kurus: int
