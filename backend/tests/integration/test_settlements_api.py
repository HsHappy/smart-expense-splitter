from typing import Any

from fastapi.testclient import TestClient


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


def setup_group_with_members(
    client: TestClient, member_count: int = 2
) -> tuple[int, list[dict[str, Any]], list[dict[str, str]]]:
    """Helper to create a group and join additional members via invite."""
    users = []
    headers_list = []
    for i in range(member_count):
        user, headers = create_authenticated_user(
            client, f"settle_user{i}_{member_count}@example.com", f"Settle User {i}"
        )
        users.append(user)
        headers_list.append(headers)

    group_resp = client.post(
        "/api/v1/groups", json={"name": "Settlement Group"}, headers=headers_list[0]
    )
    assert group_resp.status_code == 201
    group_id = group_resp.json()["id"]

    invite_resp = client.post(f"/api/v1/groups/{group_id}/invites", headers=headers_list[0])
    assert invite_resp.status_code == 201
    code = invite_resp.json()["code"]

    for i in range(1, member_count):
        join_resp = client.post("/api/v1/groups/join", json={"code": code}, headers=headers_list[i])
        assert join_resp.status_code == 200

    return group_id, users, headers_list


def test_create_pending_settlement_success(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 2)

    # User 0 pays 6000 kurus equally split between user 0 and user 1
    exp_resp = client.post(
        f"/api/v1/groups/{group_id}/expenses",
        json={
            "title": "Dinner",
            "total_amount_kurus": 6000,
            "paid_by_user_id": users[0]["id"],
            "split_type": "EQUAL",
            "participants": [{"user_id": users[0]["id"]}, {"user_id": users[1]["id"]}],
        },
        headers=headers_list[0],
    )
    assert exp_resp.status_code == 201

    # User 1 creates PENDING settlement to User 0
    settle_resp = client.post(
        f"/api/v1/groups/{group_id}/settlements",
        json={
            "to_user_id": users[0]["id"],
            "amount_kurus": 3000,
            "note": "Bank transfer via FAST",
        },
        headers=headers_list[1],
    )
    assert settle_resp.status_code == 201
    data = settle_resp.json()
    assert data["group_id"] == group_id
    assert data["from_user_id"] == users[1]["id"]
    assert data["to_user_id"] == users[0]["id"]
    assert data["amount_kurus"] == 3000
    assert data["status"] == "PENDING"
    assert data["note"] == "Bank transfer via FAST"
    assert data["has_existing_pending_warning"] is False
    assert "id" in data
    assert "created_at" in data
    assert "updated_at" in data

    # Verify GET /balances: net balances unchanged, but pending_settlements_count incremented
    bal_resp = client.get(f"/api/v1/groups/{group_id}/balances", headers=headers_list[0])
    assert bal_resp.status_code == 200
    bal_data = bal_resp.json()
    assert bal_data["pending_settlements_count"] == 1
    bal_map = {m["user_id"]: m["net_balance_kurus"] for m in bal_data["members"]}
    assert bal_map[users[0]["id"]] == 3000
    assert bal_map[users[1]["id"]] == -3000


def test_pending_settlement_overlap_warning(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 2)

    # First settlement created between User 1 -> User 0
    resp1 = client.post(
        f"/api/v1/groups/{group_id}/settlements",
        json={"to_user_id": users[0]["id"], "amount_kurus": 1000},
        headers=headers_list[1],
    )
    assert resp1.status_code == 201
    assert resp1.json()["has_existing_pending_warning"] is False

    # Second settlement created between same pair User 1 -> User 0
    resp2 = client.post(
        f"/api/v1/groups/{group_id}/settlements",
        json={"to_user_id": users[0]["id"], "amount_kurus": 2000},
        headers=headers_list[1],
    )
    assert resp2.status_code == 201
    assert resp2.json()["has_existing_pending_warning"] is True

    # GET /settlements lists both with has_existing_pending_warning == True
    list_resp = client.get(f"/api/v1/groups/{group_id}/settlements", headers=headers_list[0])
    assert list_resp.status_code == 200
    settlements = list_resp.json()
    assert len(settlements) == 2
    for s in settlements:
        assert s["has_existing_pending_warning"] is True


def test_create_settlement_validations(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 2)
    stranger, stranger_headers = create_authenticated_user(
        client, "settle_stranger@example.com", "Stranger"
    )

    # Self-settlement (to_user_id == from_user_id)
    self_resp = client.post(
        f"/api/v1/groups/{group_id}/settlements",
        json={"to_user_id": users[0]["id"], "amount_kurus": 1000},
        headers=headers_list[0],
    )
    assert self_resp.status_code in (400, 422)

    # Non-positive amount
    zero_resp = client.post(
        f"/api/v1/groups/{group_id}/settlements",
        json={"to_user_id": users[1]["id"], "amount_kurus": 0},
        headers=headers_list[0],
    )
    assert zero_resp.status_code in (400, 422)

    neg_resp = client.post(
        f"/api/v1/groups/{group_id}/settlements",
        json={"to_user_id": users[1]["id"], "amount_kurus": -500},
        headers=headers_list[0],
    )
    assert neg_resp.status_code in (400, 422)

    # Target user is not a group member
    non_member_resp = client.post(
        f"/api/v1/groups/{group_id}/settlements",
        json={"to_user_id": stranger["id"], "amount_kurus": 1000},
        headers=headers_list[0],
    )
    assert non_member_resp.status_code == 400

    # Caller is stranger (IDOR protection)
    stranger_resp = client.post(
        f"/api/v1/groups/{group_id}/settlements",
        json={"to_user_id": users[0]["id"], "amount_kurus": 1000},
        headers=stranger_headers,
    )
    assert stranger_resp.status_code == 403


def test_debtor_cannot_confirm_or_reject_only_receiver(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 2)

    # User 1 creates settlement to User 0
    resp = client.post(
        f"/api/v1/groups/{group_id}/settlements",
        json={"to_user_id": users[0]["id"], "amount_kurus": 2500},
        headers=headers_list[1],
    )
    assert resp.status_code == 201
    settlement_id = resp.json()["id"]

    # Debtor / sender (User 1) attempts confirm -> 403 Forbidden
    debtor_confirm = client.post(
        f"/api/v1/groups/{group_id}/settlements/{settlement_id}/confirm",
        headers=headers_list[1],
    )
    assert debtor_confirm.status_code == 403

    # Debtor / sender (User 1) attempts reject -> 403 Forbidden
    debtor_reject = client.post(
        f"/api/v1/groups/{group_id}/settlements/{settlement_id}/reject",
        headers=headers_list[1],
    )
    assert debtor_reject.status_code == 403


def test_receiver_confirm_updates_balances(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 2)

    # Initial expense: User 0 pays 5000 kurus split equally (2500 each)
    client.post(
        f"/api/v1/groups/{group_id}/expenses",
        json={
            "title": "Groceries",
            "total_amount_kurus": 5000,
            "paid_by_user_id": users[0]["id"],
            "split_type": "EQUAL",
            "participants": [{"user_id": users[0]["id"]}, {"user_id": users[1]["id"]}],
        },
        headers=headers_list[0],
    )

    # User 1 creates settlement of 2500 kurus to User 0
    settle_resp = client.post(
        f"/api/v1/groups/{group_id}/settlements",
        json={"to_user_id": users[0]["id"], "amount_kurus": 2500},
        headers=headers_list[1],
    )
    assert settle_resp.status_code == 201
    settlement_id = settle_resp.json()["id"]

    # User 0 (receiver) confirms settlement
    confirm_resp = client.post(
        f"/api/v1/groups/{group_id}/settlements/{settlement_id}/confirm",
        headers=headers_list[0],
    )
    assert confirm_resp.status_code == 200
    conf_data = confirm_resp.json()
    assert conf_data["status"] == "CONFIRMED"
    assert conf_data["has_existing_pending_warning"] is False

    # GET /balances: net balances must now be 0, simplified transfers empty, pending count 0
    bal_resp = client.get(f"/api/v1/groups/{group_id}/balances", headers=headers_list[0])
    assert bal_resp.status_code == 200
    bal_data = bal_resp.json()
    assert bal_data["pending_settlements_count"] == 0
    bal_map = {m["user_id"]: m["net_balance_kurus"] for m in bal_data["members"]}
    assert bal_map[users[0]["id"]] == 0
    assert bal_map[users[1]["id"]] == 0
    assert bal_data["simplified_transfers"] == []


def test_receiver_reject_settlement(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 2)

    # Initial expense: User 0 pays 4000 kurus split equally (2000 each)
    client.post(
        f"/api/v1/groups/{group_id}/expenses",
        json={
            "title": "Lunch",
            "total_amount_kurus": 4000,
            "paid_by_user_id": users[0]["id"],
            "split_type": "EQUAL",
            "participants": [{"user_id": users[0]["id"]}, {"user_id": users[1]["id"]}],
        },
        headers=headers_list[0],
    )

    # User 1 creates settlement of 2000 kurus
    settle_resp = client.post(
        f"/api/v1/groups/{group_id}/settlements",
        json={"to_user_id": users[0]["id"], "amount_kurus": 2000},
        headers=headers_list[1],
    )
    assert settle_resp.status_code == 201
    settlement_id = settle_resp.json()["id"]

    # User 0 (receiver) rejects settlement
    reject_resp = client.post(
        f"/api/v1/groups/{group_id}/settlements/{settlement_id}/reject",
        headers=headers_list[0],
    )
    assert reject_resp.status_code == 200
    assert reject_resp.json()["status"] == "REJECTED"

    # GET /balances: balances remain unchanged (+2000, -2000), pending count 0
    bal_resp = client.get(f"/api/v1/groups/{group_id}/balances", headers=headers_list[0])
    assert bal_resp.status_code == 200
    bal_data = bal_resp.json()
    assert bal_data["pending_settlements_count"] == 0
    bal_map = {m["user_id"]: m["net_balance_kurus"] for m in bal_data["members"]}
    assert bal_map[users[0]["id"]] == 2000
    assert bal_map[users[1]["id"]] == -2000


def test_sender_cancel_settlement_and_receiver_cannot_cancel(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 2)

    # User 1 creates settlement of 1500 kurus to User 0
    settle_resp = client.post(
        f"/api/v1/groups/{group_id}/settlements",
        json={"to_user_id": users[0]["id"], "amount_kurus": 1500},
        headers=headers_list[1],
    )
    assert settle_resp.status_code == 201
    settlement_id = settle_resp.json()["id"]

    # User 0 (receiver) tries to cancel -> 403 Forbidden
    unauth_cancel = client.post(
        f"/api/v1/groups/{group_id}/settlements/{settlement_id}/cancel",
        headers=headers_list[0],
    )
    assert unauth_cancel.status_code == 403

    # User 1 (sender) cancels settlement -> 200 OK
    cancel_resp = client.post(
        f"/api/v1/groups/{group_id}/settlements/{settlement_id}/cancel",
        headers=headers_list[1],
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "CANCELLED"


def test_terminal_status_transitions_return_conflict(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 2)

    # Create settlement User 1 -> User 0
    settle_resp = client.post(
        f"/api/v1/groups/{group_id}/settlements",
        json={"to_user_id": users[0]["id"], "amount_kurus": 2000},
        headers=headers_list[1],
    )
    assert settle_resp.status_code == 201
    settlement_id = settle_resp.json()["id"]

    # Confirm settlement
    confirm_resp = client.post(
        f"/api/v1/groups/{group_id}/settlements/{settlement_id}/confirm",
        headers=headers_list[0],
    )
    assert confirm_resp.status_code == 200

    # Repeating confirm on terminal status -> 409 Conflict
    re_confirm = client.post(
        f"/api/v1/groups/{group_id}/settlements/{settlement_id}/confirm",
        headers=headers_list[0],
    )
    assert re_confirm.status_code in (409, 422)

    # Reject on confirmed terminal status -> 409 Conflict
    reject_confirmed = client.post(
        f"/api/v1/groups/{group_id}/settlements/{settlement_id}/reject",
        headers=headers_list[0],
    )
    assert reject_confirmed.status_code in (409, 422)

    # Cancel on confirmed terminal status -> 409 Conflict
    cancel_confirmed = client.post(
        f"/api/v1/groups/{group_id}/settlements/{settlement_id}/cancel",
        headers=headers_list[1],
    )
    assert cancel_confirmed.status_code in (409, 422)


def test_settlements_idor_and_not_found(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 2)
    _stranger, stranger_headers = create_authenticated_user(
        client, "stranger_settle_idor@example.com", "Stranger Settle"
    )

    # Stranger cannot list settlements -> 403 Forbidden
    assert (
        client.get(
            f"/api/v1/groups/{group_id}/settlements",
            headers=stranger_headers,
        ).status_code
        == 403
    )

    # Active member requesting non-existent settlement -> 404 Not Found
    assert (
        client.post(
            f"/api/v1/groups/{group_id}/settlements/999999/confirm",
            headers=headers_list[0],
        ).status_code
        == 404
    )
