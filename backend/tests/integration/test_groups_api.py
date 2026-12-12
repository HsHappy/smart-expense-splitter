from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.infrastructure.db.models import Expense, ExpenseSplit, GroupInvite, Settlement


def create_authenticated_user(
    client: TestClient, email: str, display_name: str
) -> tuple[dict[str, Any], dict[str, str]]:
    """Register and login a user, returning user data and authorization headers."""
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "display_name": display_name, "password": "Password123!"},
    )
    assert reg.status_code == 201

    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    me = client.get("/api/v1/auth/me", headers=headers).json()
    return me, headers


def test_create_group(client: TestClient) -> None:
    user, headers = create_authenticated_user(client, "creator@example.com", "Creator")

    resp = client.post("/api/v1/groups", json={"name": "Weekend Trip"}, headers=headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "Weekend Trip"
    assert data["created_by_user_id"] == user["id"]
    assert "id" in data
    assert "members" in data
    assert len(data["members"]) == 1
    assert data["members"][0]["user_id"] == user["id"]
    assert data["members"][0]["left_at"] is None


def test_list_user_groups(client: TestClient) -> None:
    user1, headers1 = create_authenticated_user(client, "u1@example.com", "User 1")
    _user2, headers2 = create_authenticated_user(client, "u2@example.com", "User 2")

    # User 1 creates two groups
    client.post("/api/v1/groups", json={"name": "Group A"}, headers=headers1)
    client.post("/api/v1/groups", json={"name": "Group B"}, headers=headers1)

    # User 2 creates one group
    client.post("/api/v1/groups", json={"name": "Group C"}, headers=headers2)

    # User 1 lists groups
    resp1 = client.get("/api/v1/groups", headers=headers1)
    assert resp1.status_code == 200
    groups1 = resp1.json()
    assert len(groups1) == 2
    names1 = {g["name"] for g in groups1}
    assert names1 == {"Group A", "Group B"}

    # User 2 lists groups
    resp2 = client.get("/api/v1/groups", headers=headers2)
    assert resp2.status_code == 200
    groups2 = resp2.json()
    assert len(groups2) == 1
    assert groups2[0]["name"] == "Group C"


def test_group_idor_protection_for_non_members(client: TestClient) -> None:
    _user1, headers1 = create_authenticated_user(client, "owner@example.com", "Owner")
    _user2, headers2 = create_authenticated_user(client, "stranger@example.com", "Stranger")

    # Owner creates group
    group_resp = client.post("/api/v1/groups", json={"name": "Secret Project"}, headers=headers1)
    group_id = group_resp.json()["id"]

    # Stranger tries GET /groups/{id} -> 403 Forbidden
    get_resp = client.get(f"/api/v1/groups/{group_id}", headers=headers2)
    assert get_resp.status_code == 403

    # Stranger tries POST /groups/{id}/invites -> 403 Forbidden
    invite_resp = client.post(f"/api/v1/groups/{group_id}/invites", headers=headers2)
    assert invite_resp.status_code == 403


def test_create_invite_and_join_group(client: TestClient) -> None:
    _user1, headers1 = create_authenticated_user(client, "host@example.com", "Host")
    user2, headers2 = create_authenticated_user(client, "guest@example.com", "Guest")

    # Host creates group
    group_resp = client.post("/api/v1/groups", json={"name": "Dinner Party"}, headers=headers1)
    group_id = group_resp.json()["id"]

    # Host generates shareable invite
    invite_resp = client.post(f"/api/v1/groups/{group_id}/invites", headers=headers1)
    assert invite_resp.status_code == 201
    invite_data = invite_resp.json()
    assert "code" in invite_data
    assert "expires_at" in invite_data
    code = invite_data["code"]

    # Guest joins via invite code
    join_resp = client.post("/api/v1/groups/join", json={"code": code}, headers=headers2)
    assert join_resp.status_code == 200
    joined_group = join_resp.json()
    assert joined_group["id"] == group_id

    # Guest can now view the group
    get_resp = client.get(f"/api/v1/groups/{group_id}", headers=headers2)
    assert get_resp.status_code == 200
    group_details = get_resp.json()
    assert len(group_details["members"]) == 2
    member_user_ids = {m["user_id"] for m in group_details["members"]}
    assert user2["id"] in member_user_ids


def test_join_group_idempotency_for_active_member(client: TestClient) -> None:
    _user1, headers1 = create_authenticated_user(client, "idemp_host@example.com", "Host")

    # Host creates group and invite
    group_resp = client.post("/api/v1/groups", json={"name": "Hiking Club"}, headers=headers1)
    group_id = group_resp.json()["id"]
    invite_resp = client.post(f"/api/v1/groups/{group_id}/invites", headers=headers1)
    code = invite_resp.json()["code"]

    # Host joins their own group again via invite -> 200 OK without errors
    join_resp = client.post("/api/v1/groups/join", json={"code": code}, headers=headers1)
    assert join_resp.status_code == 200
    assert join_resp.json()["id"] == group_id


def test_join_group_invalid_and_expired_code(client: TestClient, db_session: Session) -> None:
    _user1, headers1 = create_authenticated_user(client, "host_exp@example.com", "Host")
    _user2, headers2 = create_authenticated_user(client, "guest_exp@example.com", "Guest")

    # Join with invalid code -> 404
    resp_404 = client.post(
        "/api/v1/groups/join", json={"code": "nonexistent_code_123"}, headers=headers2
    )
    assert resp_404.status_code == 404

    # Host creates group and invite
    group_resp = client.post("/api/v1/groups", json={"name": "Expired Club"}, headers=headers1)
    group_id = group_resp.json()["id"]
    invite_resp = client.post(f"/api/v1/groups/{group_id}/invites", headers=headers1)
    code = invite_resp.json()["code"]

    # Manually expire invite in database
    invite = db_session.query(GroupInvite).filter_by(code=code).one()
    invite.expires_at = datetime.now(UTC) - timedelta(hours=1)
    db_session.commit()

    # Guest attempts to join with expired code -> 400
    resp_400 = client.post("/api/v1/groups/join", json={"code": code}, headers=headers2)
    assert resp_400.status_code == 400
    assert "expired" in resp_400.json()["detail"].lower()


def test_leave_group_zero_balance_succeeds(client: TestClient) -> None:
    _user1, headers1 = create_authenticated_user(client, "leave_host@example.com", "Host")
    user2, headers2 = create_authenticated_user(client, "leave_guest@example.com", "Guest")

    # Host creates group and invite, Guest joins
    group_resp = client.post("/api/v1/groups", json={"name": "Book Club"}, headers=headers1)
    group_id = group_resp.json()["id"]
    invite_resp = client.post(f"/api/v1/groups/{group_id}/invites", headers=headers1)
    client.post("/api/v1/groups/join", json={"code": invite_resp.json()["code"]}, headers=headers2)

    # Guest leaves group with zero balance -> 204 No Content
    leave_resp = client.delete(f"/api/v1/groups/{group_id}/members/me", headers=headers2)
    assert leave_resp.status_code == 204

    # Guest can no longer access group -> 403 Forbidden
    get_resp = client.get(f"/api/v1/groups/{group_id}", headers=headers2)
    assert get_resp.status_code == 403

    # Group does not appear in Guest's group list
    list_resp = client.get("/api/v1/groups", headers=headers2)
    assert list_resp.status_code == 200
    assert not any(g["id"] == group_id for g in list_resp.json())


def test_leave_group_blocked_when_net_balance_nonzero(
    client: TestClient, db_session: Session
) -> None:
    user1, headers1 = create_authenticated_user(client, "debt_host@example.com", "Host")
    user2, headers2 = create_authenticated_user(client, "debt_guest@example.com", "Guest")

    # Host creates group and invite, Guest joins
    group_resp = client.post("/api/v1/groups", json={"name": "Ski Trip"}, headers=headers1)
    group_id = group_resp.json()["id"]
    invite_resp = client.post(f"/api/v1/groups/{group_id}/invites", headers=headers1)
    client.post("/api/v1/groups/join", json={"code": invite_resp.json()["code"]}, headers=headers2)

    # Seed an expense directly in DB: Host pays 10,000 kurus (100 TRY), split equally (5000 each)
    expense = Expense(
        group_id=group_id,
        paid_by_user_id=user1["id"],
        created_by_user_id=user1["id"],
        title="Chalet Rental",
        total_amount_kurus=10000,
        currency="TRY",
        split_type="EQUAL",
        entry_type="EXPENSE",
    )
    db_session.add(expense)
    db_session.flush()

    split1 = ExpenseSplit(
        expense_id=expense.id,
        user_id=user1["id"],
        share_amount_kurus=5000,
    )
    split2 = ExpenseSplit(
        expense_id=expense.id,
        user_id=user2["id"],
        share_amount_kurus=5000,
    )
    db_session.add_all([split1, split2])
    db_session.commit()

    # Host (creditor: +5000 kurus) attempts to leave -> 409 Conflict
    leave_host = client.delete(f"/api/v1/groups/{group_id}/members/me", headers=headers1)
    assert leave_host.status_code == 409
    assert "non-zero balance" in leave_host.json()["detail"].lower()

    # Guest (debtor: -5000 kurus) attempts to leave -> 409 Conflict
    leave_guest = client.delete(f"/api/v1/groups/{group_id}/members/me", headers=headers2)
    assert leave_guest.status_code == 409
    assert "non-zero balance" in leave_guest.json()["detail"].lower()

    # Seed confirmed settlement: Guest pays Host 5000 kurus
    settlement = Settlement(
        group_id=group_id,
        from_user_id=user2["id"],
        to_user_id=user1["id"],
        amount_kurus=5000,
        status="CONFIRMED",
        note="Settle chalet share",
    )
    db_session.add(settlement)
    db_session.commit()

    # Now both have 0 net balance -> Guest can leave successfully
    leave_guest_ok = client.delete(f"/api/v1/groups/{group_id}/members/me", headers=headers2)
    assert leave_guest_ok.status_code == 204


def test_leave_group_non_member_returns_403(client: TestClient) -> None:
    _user1, headers1 = create_authenticated_user(client, "owner_nm@example.com", "Owner")
    _user2, headers2 = create_authenticated_user(client, "stranger_nm@example.com", "Stranger")

    group_resp = client.post("/api/v1/groups", json={"name": "Private Club"}, headers=headers1)
    group_id = group_resp.json()["id"]

    # Stranger attempts to leave group they are not in -> 403 Forbidden
    leave_resp = client.delete(f"/api/v1/groups/{group_id}/members/me", headers=headers2)
    assert leave_resp.status_code == 403


def test_leave_group_uses_for_update_row_lock(client: TestClient) -> None:
    from sqlalchemy import select
    from sqlalchemy.exc import OperationalError

    from app.application.group_service import lock_group_for_update
    from app.infrastructure.db.models import Group
    from tests.conftest import TestingSessionLocal

    _user1, headers1 = create_authenticated_user(client, "lock_owner@example.com", "Owner")
    _user2, headers2 = create_authenticated_user(client, "lock_member@example.com", "Member")

    group_resp = client.post("/api/v1/groups", json={"name": "Lock Test Group"}, headers=headers1)
    group_id = group_resp.json()["id"]

    invite_resp = client.post(f"/api/v1/groups/{group_id}/invites", headers=headers1)
    client.post("/api/v1/groups/join", json={"code": invite_resp.json()["code"]}, headers=headers2)

    # Session A acquires FOR UPDATE lock on the group row
    session_a = TestingSessionLocal()
    session_b = TestingSessionLocal()
    try:
        locked_group = lock_group_for_update(session_a, group_id)
        assert locked_group is not None
        assert locked_group.id == group_id

        # Concurrent session B attempting lock with NOWAIT must raise OperationalError
        with pytest.raises(OperationalError):
            session_b.execute(
                select(Group).where(Group.id == group_id).with_for_update(nowait=True)
            )
    finally:
        session_b.close()
        session_a.rollback()
        session_a.close()

    # Now that the lock is released, leave_group executes successfully
    leave_resp = client.delete(f"/api/v1/groups/{group_id}/members/me", headers=headers2)
    assert leave_resp.status_code == 204


def test_leave_nonexistent_group_returns_404(client: TestClient) -> None:
    _user, headers = create_authenticated_user(client, "ghost@example.com", "Ghost")
    leave_resp = client.delete("/api/v1/groups/999999/members/me", headers=headers)
    assert leave_resp.status_code == 404
