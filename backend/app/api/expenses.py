from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, get_expense_parser
from app.api.schemas import (
    ExpenseCreateRequest,
    ExpenseParseRequest,
    ExpenseResponse,
    ExpenseUpdateRequest,
    GroupBalancesResponse,
    MemberBalanceResponse,
    TransferSuggestionResponse,
)
from app.application.dtos import ExpenseParticipantInputDTO
from app.application.expense_service import (
    ExpenseAccessDeniedError,
    ExpenseAlreadyReversedError,
    ExpenseCannotReverseReversalError,
    ExpenseNotFoundError,
    ExpenseService,
    InvalidSplitError,
)
from app.application.group_service import GroupNotFoundError
from app.application.parser_service import (
    ExpenseDraft,
    ExpenseParser,
    ParserAccessDeniedError,
    ParserService,
)
from app.infrastructure.db.models import User

router = APIRouter(prefix="/groups", tags=["expenses"])


@router.post(
    "/{group_id}/expenses",
    response_model=ExpenseResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_expense(
    group_id: int,
    payload: ExpenseCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ExpenseResponse:
    """Create a new expense entry with deterministic split allocation."""
    service = ExpenseService(db)
    participant_dtos = [
        ExpenseParticipantInputDTO(user_id=p.user_id, value=p.value) for p in payload.participants
    ]
    try:
        expense = service.create_expense(
            group_id=group_id,
            creator_id=current_user.id,
            title=payload.title,
            total_amount_kurus=payload.total_amount_kurus,
            paid_by_user_id=payload.paid_by_user_id,
            split_type=payload.split_type,
            participants=participant_dtos,
        )
    except ExpenseAccessDeniedError as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not an active member of this group",
        ) from err
    except GroupNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        ) from err
    except InvalidSplitError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        ) from err

    return ExpenseResponse.model_validate(expense)


@router.post(
    "/{group_id}/expenses/parse",
    response_model=ExpenseDraft,
    status_code=status.HTTP_200_OK,
)
async def parse_expense(
    group_id: int,
    payload: ExpenseParseRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    parser: Annotated[ExpenseParser, Depends(get_expense_parser)],
) -> ExpenseDraft:
    """Parse a natural-language expense sentence into a non-persisted ExpenseDraft preview."""
    service = ParserService(db=db, parser=parser)
    try:
        return await service.parse_expense(
            group_id=group_id,
            user_id=current_user.id,
            text=payload.text,
        )
    except (ExpenseAccessDeniedError, ParserAccessDeniedError) as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not an active member of this group",
        ) from err
    except GroupNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        ) from err


@router.get(
    "/{group_id}/expenses",
    response_model=list[ExpenseResponse],
    status_code=status.HTTP_200_OK,
)
def list_expenses(
    group_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[ExpenseResponse]:
    """List all chronological immutable ledger entries for a group."""
    service = ExpenseService(db)
    try:
        expenses_with_status = service.list_expenses(
            group_id=group_id,
            user_id=current_user.id,
        )
    except ExpenseAccessDeniedError as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not an active member of this group",
        ) from err
    except GroupNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        ) from err

    result: list[ExpenseResponse] = []
    for exp, is_rev in expenses_with_status:
        resp = ExpenseResponse.model_validate(exp)
        resp.is_reversed = is_rev
        result.append(resp)
    return result


@router.post(
    "/{group_id}/expenses/{expense_id}/reverse",
    response_model=ExpenseResponse,
    status_code=status.HTTP_201_CREATED,
)
def reverse_expense(
    group_id: int,
    expense_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ExpenseResponse:
    """Append a negating REVERSAL entry for an expense."""
    service = ExpenseService(db)
    try:
        reversal = service.reverse_expense(
            group_id=group_id,
            expense_id=expense_id,
            user_id=current_user.id,
        )
    except ExpenseAccessDeniedError as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(err),
        ) from err
    except (GroupNotFoundError, ExpenseNotFoundError) as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Expense or group not found",
        ) from err
    except ExpenseCannotReverseReversalError as err:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(err),
        ) from err
    except ExpenseAlreadyReversedError as err:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(err),
        ) from err

    return ExpenseResponse.model_validate(reversal)


@router.put(
    "/{group_id}/expenses/{expense_id}",
    response_model=ExpenseResponse,
    status_code=status.HTTP_200_OK,
)
def update_expense(
    group_id: int,
    expense_id: int,
    payload: ExpenseUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ExpenseResponse:
    """Atomically reverse the original expense and insert replacement expense."""
    service = ExpenseService(db)
    participant_dtos = [
        ExpenseParticipantInputDTO(user_id=p.user_id, value=p.value) for p in payload.participants
    ]
    try:
        new_expense = service.update_expense(
            group_id=group_id,
            expense_id=expense_id,
            user_id=current_user.id,
            title=payload.title,
            total_amount_kurus=payload.total_amount_kurus,
            paid_by_user_id=payload.paid_by_user_id,
            split_type=payload.split_type,
            participants=participant_dtos,
        )
    except ExpenseAccessDeniedError as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(err),
        ) from err
    except (GroupNotFoundError, ExpenseNotFoundError) as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Expense or group not found",
        ) from err
    except ExpenseCannotReverseReversalError as err:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(err),
        ) from err
    except ExpenseAlreadyReversedError as err:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(err),
        ) from err
    except InvalidSplitError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        ) from err

    return ExpenseResponse.model_validate(new_expense)


@router.get(
    "/{group_id}/balances",
    response_model=GroupBalancesResponse,
    status_code=status.HTTP_200_OK,
)
def get_group_balances(
    group_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> GroupBalancesResponse:
    """Compute member net balances, debt simplifications, and pending settlement count."""
    service = ExpenseService(db)
    try:
        member_balances, transfers, pending_count = service.get_group_balances(
            group_id=group_id,
            user_id=current_user.id,
        )
    except ExpenseAccessDeniedError as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not an active member of this group",
        ) from err
    except GroupNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        ) from err

    return GroupBalancesResponse(
        members=[
            MemberBalanceResponse(user_id=m.user_id, net_balance_kurus=m.net_balance_kurus)
            for m in member_balances
        ],
        simplified_transfers=[TransferSuggestionResponse.model_validate(t) for t in transfers],
        pending_settlements_count=pending_count,
    )
