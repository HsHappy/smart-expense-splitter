from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.api.schemas import (
    GroupCreateRequest,
    GroupInviteCreateRequest,
    GroupInviteResponse,
    GroupJoinRequest,
    GroupResponse,
)
from app.application.group_service import (
    GroupAccessDeniedError,
    GroupNotFoundError,
    GroupService,
    InviteExpiredError,
    InviteNotFoundError,
    NonZeroBalanceError,
)
from app.infrastructure.db.models import User

router = APIRouter(prefix="/groups", tags=["groups"])


@router.post("", response_model=GroupResponse, status_code=status.HTTP_201_CREATED)
def create_group(
    payload: GroupCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> GroupResponse:
    """Create a new expense group with the authenticated user as owner."""
    service = GroupService(db)
    group = service.create_group(name=payload.name, creator_id=current_user.id)
    return GroupResponse.model_validate(group)


@router.get("", response_model=list[GroupResponse], status_code=status.HTTP_200_OK)
def list_groups(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[GroupResponse]:
    """List all groups where the authenticated user is an active member."""
    service = GroupService(db)
    groups = service.list_user_groups(user_id=current_user.id)
    return [GroupResponse.model_validate(g) for g in groups]


@router.post("/join", response_model=GroupResponse, status_code=status.HTTP_200_OK)
def join_group(
    payload: GroupJoinRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> GroupResponse:
    """Join an existing group using a shareable invite code."""
    service = GroupService(db)
    try:
        group = service.join_group(code=payload.code, user_id=current_user.id)
    except InviteNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invite code not found",
        ) from err
    except InviteExpiredError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invite code has expired",
        ) from err
    except GroupNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        ) from err

    return GroupResponse.model_validate(group)


@router.get("/{group_id}", response_model=GroupResponse, status_code=status.HTTP_200_OK)
def get_group(
    group_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> GroupResponse:
    """Retrieve group details for an active member."""
    service = GroupService(db)
    try:
        group = service.get_group_for_member(group_id=group_id, user_id=current_user.id)
    except GroupAccessDeniedError as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not an active member of this group",
        ) from err
    except GroupNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        ) from err

    return GroupResponse.model_validate(group)


@router.post(
    "/{group_id}/invites",
    response_model=GroupInviteResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_invite(
    group_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    payload: GroupInviteCreateRequest | None = None,
) -> GroupInviteResponse:
    """Create a shareable invite code for the group."""
    service = GroupService(db)
    expires_in_days = payload.expires_in_days if payload is not None else 7
    try:
        invite = service.create_invite(
            group_id=group_id,
            creator_id=current_user.id,
            expires_in_days=expires_in_days,
        )
    except GroupAccessDeniedError as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not an active member of this group",
        ) from err

    return GroupInviteResponse.model_validate(invite)


@router.delete("/{group_id}/members/me", status_code=status.HTTP_204_NO_CONTENT)
def leave_group(
    group_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Leave a group, protected by zero net balance check."""
    service = GroupService(db)
    try:
        service.leave_group(group_id=group_id, user_id=current_user.id)
    except GroupNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        ) from err
    except GroupAccessDeniedError as err:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not an active member of this group",
        ) from err
    except NonZeroBalanceError as err:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(err),
        ) from err

    return Response(status_code=status.HTTP_204_NO_CONTENT)
