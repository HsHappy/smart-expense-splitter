"""Domain money arithmetic and deterministic expense split allocation."""

from dataclasses import dataclass
from enum import StrEnum


class DomainValidationError(Exception):
    """Domain validation error raised when financial invariants are violated."""

    pass


class SplitType(StrEnum):
    """Supported split strategy types."""

    EQUAL = "EQUAL"
    EXACT = "EXACT"
    PERCENTAGE = "PERCENTAGE"


@dataclass(frozen=True)
class SplitParticipantInput:
    """Participant input for split allocation.

    value interpretation:
    - EQUAL: None (must not be specified)
    - EXACT: exact share amount in kuruş (int >= 0)
    - PERCENTAGE: basis points in 0..10000 (int, where 10000 = 100.00%)
    """

    user_id: int
    value: int | None = None


@dataclass(frozen=True)
class AllocatedSplit:
    """Final calculated share for a participant in kuruş."""

    user_id: int
    share_amount_kurus: int


def allocate_splits(
    total_amount_kurus: int,
    split_type: SplitType,
    participants: list[SplitParticipantInput],
) -> list[AllocatedSplit]:
    """Allocate total_amount_kurus among participants deterministically using integer math.

    Invariants enforced:
    - total_amount_kurus > 0
    - non-empty participants list
    - unique positive user_id for each participant
    - sorted by user_id ascending before remainder distribution
    - EQUAL: all participant values must be None. Remainder (total % n) distributed
      1 kuruş each to first remainder participants (sorted by user_id ascending).
    - EXACT: sum of participant kuruş values == total_amount_kurus. Each value >= 0.
    - PERCENTAGE: sum of participant bps values == 10000 (100.00%). Each value >= 0.
      Base share is integer floor: (total * bps) // 10000.
      Remainder (total - sum(base_shares)) distributed 1 kuruş each to first remainder
      participants (sorted by user_id ascending).
    """
    if total_amount_kurus <= 0:
        raise DomainValidationError(
            f"total_amount_kurus must be greater than 0, got {total_amount_kurus}"
        )

    if not participants:
        raise DomainValidationError("participants list must not be empty")

    seen_user_ids: set[int] = set()
    for p in participants:
        if p.user_id <= 0:
            raise DomainValidationError(f"user_id must be a positive integer, got {p.user_id}")
        if p.user_id in seen_user_ids:
            raise DomainValidationError(f"Duplicate user_id in split: {p.user_id}")
        seen_user_ids.add(p.user_id)

    sorted_participants = sorted(participants, key=lambda p: p.user_id)
    n = len(sorted_participants)

    if split_type == SplitType.EQUAL:
        for p in sorted_participants:
            if p.value is not None:
                raise DomainValidationError(
                    f"EQUAL split participants must have value=None, "
                    f"user {p.user_id} has value={p.value}"
                )

        base_share = total_amount_kurus // n
        remainder = total_amount_kurus % n

        result = [
            AllocatedSplit(
                user_id=p.user_id,
                share_amount_kurus=base_share + (1 if i < remainder else 0),
            )
            for i, p in enumerate(sorted_participants)
        ]

    elif split_type == SplitType.EXACT:
        exact_shares: list[int] = []
        for p in sorted_participants:
            if p.value is None:
                raise DomainValidationError(f"Missing exact kuruş value for user {p.user_id}")
            if p.value < 0:
                raise DomainValidationError(
                    f"Exact kuruş value must be non-negative, got {p.value} for user {p.user_id}"
                )
            exact_shares.append(p.value)

        if sum(exact_shares) != total_amount_kurus:
            raise DomainValidationError(
                f"Sum of exact shares ({sum(exact_shares)}) "
                f"does not equal total_amount_kurus ({total_amount_kurus})"
            )

        result = [
            AllocatedSplit(user_id=p.user_id, share_amount_kurus=share)
            for p, share in zip(sorted_participants, exact_shares, strict=True)
        ]

    elif split_type == SplitType.PERCENTAGE:
        bps_values: list[int] = []
        for p in sorted_participants:
            if p.value is None:
                raise DomainValidationError(
                    f"Missing percentage basis points value for user {p.user_id}"
                )
            if p.value < 0 or p.value > 10000:
                raise DomainValidationError(
                    f"Percentage basis points must be in range 0..10000, "
                    f"got {p.value} for user {p.user_id}"
                )
            bps_values.append(p.value)

        if sum(bps_values) != 10000:
            raise DomainValidationError(
                f"Sum of percentage basis points ({sum(bps_values)}) "
                f"must equal 10000 (100%), got {sum(bps_values)}"
            )

        base_shares = [(total_amount_kurus * bps) // 10000 for bps in bps_values]
        remainder = total_amount_kurus - sum(base_shares)

        result = [
            AllocatedSplit(
                user_id=p.user_id,
                share_amount_kurus=base_shares[i] + (1 if i < remainder else 0),
            )
            for i, p in enumerate(sorted_participants)
        ]

    else:
        raise DomainValidationError(f"Unsupported split type: {split_type}")

    # Invariant check: sum of allocated splits must exactly equal total_amount_kurus
    allocated_total = sum(s.share_amount_kurus for s in result)
    if allocated_total != total_amount_kurus:
        raise DomainValidationError(
            f"Allocation invariant violated: allocated sum {allocated_total} != "
            f"total {total_amount_kurus}"
        )

    return result
