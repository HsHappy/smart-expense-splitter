from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.api.schemas import SettlementCreateRequest, SettlementResponse
from app.application.group_service import GroupNotFoundError
from app.application.settlement_service import (
    InvalidSettlementError,
    SettlementAccessDeniedError,
    SettlementNotFoundError,
    SettlementService,
    SettlementStateConflictError,
)
from app.infrastructure.db.models import User

router = APIRouter(prefix="/groups", tags=["settlements"])


@router.post(
    "/{group_id}/settlements",
    response_model=SettlementResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_settlement(
    group_id: int,
    payload: SettlementCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> SettlementResponse:
    """Create a new peer-to-peer settlement payment in PENDING status."""
    service = SettlementService(db)
    try:
        settlement, has_warning = service.create_settlement(
            group_id=group_id,
            from_user_id=current_user.id,
            to_user_id=payload.to_user_id,
            amount_kurus=payload.amount_kurus,
            note=payload.note,
        )
    except SettlementAccessDeniedError as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(err),
        ) from err
    except GroupNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(err),
        ) from err
    except InvalidSettlementError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        ) from err

    resp = SettlementResponse.model_validate(settlement)
    resp.has_existing_pending_warning = has_warning
    return resp


@router.get(
    "/{group_id}/settlements",
    response_model=list[SettlementResponse],
    status_code=status.HTTP_200_OK,
)
def list_settlements(
    group_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[SettlementResponse]:
    """List all settlements for a group."""
    service = SettlementService(db)
    try:
        settlements_with_warnings = service.list_settlements(
            group_id=group_id,
            user_id=current_user.id,
        )
    except SettlementAccessDeniedError as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(err),
        ) from err
    except GroupNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(err),
        ) from err

    result: list[SettlementResponse] = []
    for settlement, warning in settlements_with_warnings:
        resp = SettlementResponse.model_validate(settlement)
        resp.has_existing_pending_warning = warning
        result.append(resp)
    return result


@router.post(
    "/{group_id}/settlements/{settlement_id}/confirm",
    response_model=SettlementResponse,
    status_code=status.HTTP_200_OK,
)
def confirm_settlement(
    group_id: int,
    settlement_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> SettlementResponse:
    """Confirm a pending settlement. Only the recipient may confirm."""
    service = SettlementService(db)
    try:
        settlement = service.confirm_settlement(
            group_id=group_id,
            settlement_id=settlement_id,
            actor_id=current_user.id,
        )
    except SettlementAccessDeniedError as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(err),
        ) from err
    except (GroupNotFoundError, SettlementNotFoundError) as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(err),
        ) from err
    except SettlementStateConflictError as err:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(err),
        ) from err

    resp = SettlementResponse.model_validate(settlement)
    resp.has_existing_pending_warning = False
    return resp


@router.post(
    "/{group_id}/settlements/{settlement_id}/reject",
    response_model=SettlementResponse,
    status_code=status.HTTP_200_OK,
)
def reject_settlement(
    group_id: int,
    settlement_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> SettlementResponse:
    """Reject a pending settlement. Only the recipient may reject."""
    service = SettlementService(db)
    try:
        settlement = service.reject_settlement(
            group_id=group_id,
            settlement_id=settlement_id,
            actor_id=current_user.id,
        )
    except SettlementAccessDeniedError as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(err),
        ) from err
    except (GroupNotFoundError, SettlementNotFoundError) as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(err),
        ) from err
    except SettlementStateConflictError as err:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(err),
        ) from err

    resp = SettlementResponse.model_validate(settlement)
    resp.has_existing_pending_warning = False
    return resp


@router.post(
    "/{group_id}/settlements/{settlement_id}/cancel",
    response_model=SettlementResponse,
    status_code=status.HTTP_200_OK,
)
def cancel_settlement(
    group_id: int,
    settlement_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> SettlementResponse:
    """Cancel a pending settlement. Only the sender may cancel."""
    service = SettlementService(db)
    try:
        settlement = service.cancel_settlement(
            group_id=group_id,
            settlement_id=settlement_id,
            actor_id=current_user.id,
        )
    except SettlementAccessDeniedError as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(err),
        ) from err
    except (GroupNotFoundError, SettlementNotFoundError) as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(err),
        ) from err
    except SettlementStateConflictError as err:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(err),
        ) from err

    resp = SettlementResponse.model_validate(settlement)
    resp.has_existing_pending_warning = False
    return resp
