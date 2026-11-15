import pytest

from app.domain.money import (
    DomainValidationError,
    SplitParticipantInput,
    SplitType,
    allocate_splits,
)


def test_equal_split_distributes_remainder_by_sorted_user_id() -> None:
    result = allocate_splits(
        100,
        SplitType.EQUAL,
        [SplitParticipantInput(3), SplitParticipantInput(1), SplitParticipantInput(2)],
    )
    assert [(s.user_id, s.share_amount_kurus) for s in result] == [
        (1, 34),
        (2, 33),
        (3, 33),
    ]
    assert sum(s.share_amount_kurus for s in result) == 100


def test_percentage_split_uses_basis_points_and_distributes_remainder() -> None:
    result = allocate_splits(
        101,
        SplitType.PERCENTAGE,
        [SplitParticipantInput(1, 5000), SplitParticipantInput(2, 5000)],
    )
    assert [(s.user_id, s.share_amount_kurus) for s in result] == [(1, 51), (2, 50)]


def test_exact_split_validates_sum_equals_total() -> None:
    with pytest.raises(DomainValidationError):
        allocate_splits(
            500,
            SplitType.EXACT,
            [SplitParticipantInput(1, 200), SplitParticipantInput(2, 200)],
        )


@pytest.mark.parametrize(
    "total,participants",
    [
        (0, [SplitParticipantInput(1)]),
        (-100, [SplitParticipantInput(1)]),
        (100, []),
        (100, [SplitParticipantInput(1), SplitParticipantInput(1)]),
    ],
)
def test_rejects_degenerate_split_inputs(
    total: int, participants: list[SplitParticipantInput]
) -> None:
    with pytest.raises(DomainValidationError):
        allocate_splits(total, SplitType.EQUAL, participants)
