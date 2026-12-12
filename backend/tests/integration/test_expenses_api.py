from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.infrastructure.db.models import Settlement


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
    client: TestClient, member_count: int = 3
) -> tuple[int, list[dict[str, Any]], list[dict[str, str]]]:
    """Helper to create a group and join additional members via invite."""
    users = []
    headers_list = []
    for i in range(member_count):
        user, headers = create_authenticated_user(
            client, f"user{i}_{member_count}@example.com", f"User {i}"
        )
        users.append(user)
        headers_list.append(headers)

    # User 0 creates group
    group_resp = client.post("/api/v1/groups", json={"name": "Test Group"}, headers=headers_list[0])
    assert group_resp.status_code == 201
    group_id = group_resp.json()["id"]

    # Generate invite
    invite_resp = client.post(f"/api/v1/groups/{group_id}/invites", headers=headers_list[0])
    assert invite_resp.status_code == 201
    code = invite_resp.json()["code"]

    # Other users join
    for i in range(1, member_count):
        join_resp = client.post("/api/v1/groups/join", json={"code": code}, headers=headers_list[i])
        assert join_resp.status_code == 200

    return group_id, users, headers_list


def test_create_expense_equal_split(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 3)

    payload = {
        "title": "Grocery Shopping",
        "total_amount_kurus": 9000,
        "paid_by_user_id": users[0]["id"],
        "split_type": "EQUAL",
        "participants": [
            {"user_id": users[0]["id"]},
            {"user_id": users[1]["id"]},
            {"user_id": users[2]["id"]},
        ],
    }

    resp = client.post(f"/api/v1/groups/{group_id}/expenses", json=payload, headers=headers_list[0])
    assert resp.status_code == 201
    data = resp.json()
    assert data["title"] == "Grocery Shopping"
    assert data["total_amount_kurus"] == 9000
    assert data["paid_by_user_id"] == users[0]["id"]
    assert data["created_by_user_id"] == users[0]["id"]
    assert data["entry_type"] == "EXPENSE"
    assert data["reverses_expense_id"] is None
    assert data["is_reversed"] is False
    assert len(data["splits"]) == 3
    for split in data["splits"]:
        assert split["share_amount_kurus"] == 3000


def test_create_expense_uneven_remainder_split(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 3)

    # 100 kurus split equally across 3 participants
    payload = {
        "title": "Uneven Coffee",
        "total_amount_kurus": 100,
        "paid_by_user_id": users[0]["id"],
        "split_type": "EQUAL",
        "participants": [
            {"user_id": users[2]["id"]},
            {"user_id": users[0]["id"]},
            {"user_id": users[1]["id"]},
        ],
    }

    resp = client.post(f"/api/v1/groups/{group_id}/expenses", json=payload, headers=headers_list[0])
    assert resp.status_code == 201
    data = resp.json()

    # Remainder 100 % 3 = 1 kurus must go to lowest user_id
    sorted_user_ids = sorted([u["id"] for u in users])
    splits_by_user = {s["user_id"]: s["share_amount_kurus"] for s in data["splits"]}
    assert splits_by_user[sorted_user_ids[0]] == 34
    assert splits_by_user[sorted_user_ids[1]] == 33
    assert splits_by_user[sorted_user_ids[2]] == 33
    assert sum(splits_by_user.values()) == 100


def test_create_expense_exact_and_percentage_split(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 2)

    # EXACT
    exact_payload = {
        "title": "Exact Dinner",
        "total_amount_kurus": 7500,
        "paid_by_user_id": users[0]["id"],
        "split_type": "EXACT",
        "participants": [
            {"user_id": users[0]["id"], "value": 3000},
            {"user_id": users[1]["id"], "value": 4500},
        ],
    }
    exact_resp = client.post(
        f"/api/v1/groups/{group_id}/expenses", json=exact_payload, headers=headers_list[0]
    )
    assert exact_resp.status_code == 201
    exact_splits = {s["user_id"]: s["share_amount_kurus"] for s in exact_resp.json()["splits"]}
    assert exact_splits[users[0]["id"]] == 3000
    assert exact_splits[users[1]["id"]] == 4500

    # PERCENTAGE (60% and 40% = 6000 bps and 4000 bps)
    pct_payload = {
        "title": "Percentage Taxi",
        "total_amount_kurus": 10000,
        "paid_by_user_id": users[1]["id"],
        "split_type": "PERCENTAGE",
        "participants": [
            {"user_id": users[0]["id"], "value": 6000},
            {"user_id": users[1]["id"], "value": 4000},
        ],
    }
    pct_resp = client.post(
        f"/api/v1/groups/{group_id}/expenses", json=pct_payload, headers=headers_list[1]
    )
    assert pct_resp.status_code == 201
    pct_splits = {s["user_id"]: s["share_amount_kurus"] for s in pct_resp.json()["splits"]}
    assert pct_splits[users[0]["id"]] == 6000
    assert pct_splits[users[1]["id"]] == 4000


def test_reject_non_member_payer_or_participant(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 2)
    stranger, _stranger_headers = create_authenticated_user(
        client, "stranger_exp@example.com", "Stranger"
    )

    # Non-member payer
    resp_payer = client.post(
        f"/api/v1/groups/{group_id}/expenses",
        json={
            "title": "Invalid Payer",
            "total_amount_kurus": 5000,
            "paid_by_user_id": stranger["id"],
            "split_type": "EQUAL",
            "participants": [{"user_id": users[0]["id"]}, {"user_id": users[1]["id"]}],
        },
        headers=headers_list[0],
    )
    assert resp_payer.status_code == 400

    # Non-member participant
    resp_part = client.post(
        f"/api/v1/groups/{group_id}/expenses",
        json={
            "title": "Invalid Participant",
            "total_amount_kurus": 5000,
            "paid_by_user_id": users[0]["id"],
            "split_type": "EQUAL",
            "participants": [{"user_id": users[0]["id"]}, {"user_id": stranger["id"]}],
        },
        headers=headers_list[0],
    )
    assert resp_part.status_code == 400


def test_idor_protection_for_non_members(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 2)
    _stranger, stranger_headers = create_authenticated_user(
        client, "stranger_idor@example.com", "Stranger IDOR"
    )

    # Create one valid expense
    exp_resp = client.post(
        f"/api/v1/groups/{group_id}/expenses",
        json={
            "title": "Team Lunch",
            "total_amount_kurus": 4000,
            "paid_by_user_id": users[0]["id"],
            "split_type": "EQUAL",
            "participants": [{"user_id": users[0]["id"]}, {"user_id": users[1]["id"]}],
        },
        headers=headers_list[0],
    )
    assert exp_resp.status_code == 201
    expense_id = exp_resp.json()["id"]

    # Stranger calls endpoints -> 403 Forbidden
    assert (
        client.get(f"/api/v1/groups/{group_id}/expenses", headers=stranger_headers).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/groups/{group_id}/expenses",
            json={
                "title": "Sneak Expense",
                "total_amount_kurus": 1000,
                "paid_by_user_id": users[0]["id"],
                "split_type": "EQUAL",
                "participants": [{"user_id": users[0]["id"]}],
            },
            headers=stranger_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/groups/{group_id}/expenses/{expense_id}/reverse", headers=stranger_headers
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"/api/v1/groups/{group_id}/expenses/{expense_id}",
            json={
                "title": "Edited",
                "total_amount_kurus": 2000,
                "paid_by_user_id": users[0]["id"],
                "split_type": "EQUAL",
                "participants": [{"user_id": users[0]["id"]}],
            },
            headers=stranger_headers,
        ).status_code
        == 403
    )
    assert (
        client.get(f"/api/v1/groups/{group_id}/balances", headers=stranger_headers).status_code
        == 403
    )


def test_authorized_vs_unauthorized_reversal_and_edit(client: TestClient) -> None:
    # Founder is user 0. User 1 will be payer. User 0 will be creator of expense.
    # User 2 is just a regular member (neither founder, payer, nor creator).
    group_id, users, headers_list = setup_group_with_members(client, 3)

    # User 0 creates expense where User 1 is payer
    exp_resp = client.post(
        f"/api/v1/groups/{group_id}/expenses",
        json={
            "title": "Hotel Stay",
            "total_amount_kurus": 12000,
            "paid_by_user_id": users[1]["id"],
            "split_type": "EQUAL",
            "participants": [
                {"user_id": users[0]["id"]},
                {"user_id": users[1]["id"]},
                {"user_id": users[2]["id"]},
            ],
        },
        headers=headers_list[0],  # User 0 is creator
    )
    assert exp_resp.status_code == 201
    expense_id = exp_resp.json()["id"]

    # User 2 (not creator, not payer, not founder) attempts reverse -> 403 Forbidden
    rev_unauth = client.post(
        f"/api/v1/groups/{group_id}/expenses/{expense_id}/reverse", headers=headers_list[2]
    )
    assert rev_unauth.status_code == 403

    # User 2 attempts edit -> 403 Forbidden
    edit_unauth = client.put(
        f"/api/v1/groups/{group_id}/expenses/{expense_id}",
        json={
            "title": "Hacked Hotel",
            "total_amount_kurus": 15000,
            "paid_by_user_id": users[1]["id"],
            "split_type": "EQUAL",
            "participants": [{"user_id": users[1]["id"]}],
        },
        headers=headers_list[2],
    )
    assert edit_unauth.status_code == 403

    # User 1 (payer) can reverse -> 201 Created
    rev_auth = client.post(
        f"/api/v1/groups/{group_id}/expenses/{expense_id}/reverse", headers=headers_list[1]
    )
    assert rev_auth.status_code == 201
    reversal_data = rev_auth.json()
    assert reversal_data["entry_type"] == "REVERSAL"
    assert reversal_data["reverses_expense_id"] == expense_id


def test_double_reversal_and_reversing_reversal_rejected(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 2)

    exp_resp = client.post(
        f"/api/v1/groups/{group_id}/expenses",
        json={
            "title": "Museum Tickets",
            "total_amount_kurus": 6000,
            "paid_by_user_id": users[0]["id"],
            "split_type": "EQUAL",
            "participants": [{"user_id": users[0]["id"]}, {"user_id": users[1]["id"]}],
        },
        headers=headers_list[0],
    )
    assert exp_resp.status_code == 201
    expense_id = exp_resp.json()["id"]

    # First reversal succeeds
    rev_resp = client.post(
        f"/api/v1/groups/{group_id}/expenses/{expense_id}/reverse", headers=headers_list[0]
    )
    assert rev_resp.status_code == 201
    reversal_id = rev_resp.json()["id"]

    # Second reversal of same expense -> 409 Conflict
    rev2_resp = client.post(
        f"/api/v1/groups/{group_id}/expenses/{expense_id}/reverse", headers=headers_list[0]
    )
    assert rev2_resp.status_code == 409

    # Reversing the reversal entry itself -> 422 Unprocessable Entity
    rev_of_rev_resp = client.post(
        f"/api/v1/groups/{group_id}/expenses/{reversal_id}/reverse", headers=headers_list[0]
    )
    assert rev_of_rev_resp.status_code in (409, 422)


def test_atomic_put_edit(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 2)

    # Initial expense: 6000 kurus split equally (3000 each)
    exp_resp = client.post(
        f"/api/v1/groups/{group_id}/expenses",
        json={
            "title": "Dinner v1",
            "total_amount_kurus": 6000,
            "paid_by_user_id": users[0]["id"],
            "split_type": "EQUAL",
            "participants": [{"user_id": users[0]["id"]}, {"user_id": users[1]["id"]}],
        },
        headers=headers_list[0],
    )
    assert exp_resp.status_code == 201
    expense_id = exp_resp.json()["id"]

    # Check initial balances: user 0 has +3000, user 1 has -3000
    bal_v1 = client.get(f"/api/v1/groups/{group_id}/balances", headers=headers_list[0]).json()
    bal_v1_map = {m["user_id"]: m["net_balance_kurus"] for m in bal_v1["members"]}
    assert bal_v1_map[users[0]["id"]] == 3000
    assert bal_v1_map[users[1]["id"]] == -3000

    # PUT Edit: change to 10000 kurus
    edit_resp = client.put(
        f"/api/v1/groups/{group_id}/expenses/{expense_id}",
        json={
            "title": "Dinner v2 (Edited)",
            "total_amount_kurus": 10000,
            "paid_by_user_id": users[0]["id"],
            "split_type": "EQUAL",
            "participants": [{"user_id": users[0]["id"]}, {"user_id": users[1]["id"]}],
        },
        headers=headers_list[0],
    )
    assert edit_resp.status_code == 200
    new_expense = edit_resp.json()
    assert new_expense["id"] != expense_id
    assert new_expense["title"] == "Dinner v2 (Edited)"
    assert new_expense["total_amount_kurus"] == 10000
    assert new_expense["entry_type"] == "EXPENSE"

    # GET /expenses must list 3 entries: original (is_reversed=True), reversal, new expense
    list_resp = client.get(f"/api/v1/groups/{group_id}/expenses", headers=headers_list[0])
    assert list_resp.status_code == 200
    entries = list_resp.json()
    assert len(entries) == 3

    orig_entry = next(e for e in entries if e["id"] == expense_id)
    assert orig_entry["is_reversed"] is True

    reversal_entry = next(e for e in entries if e["entry_type"] == "REVERSAL")
    assert reversal_entry["reverses_expense_id"] == expense_id

    new_entry = next(e for e in entries if e["id"] == new_expense["id"])
    assert new_entry["is_reversed"] is False

    # Check updated balances: user 0 has +5000, user 1 has -5000
    bal_v2 = client.get(f"/api/v1/groups/{group_id}/balances", headers=headers_list[0]).json()
    bal_v2_map = {m["user_id"]: m["net_balance_kurus"] for m in bal_v2["members"]}
    assert bal_v2_map[users[0]["id"]] == 5000
    assert bal_v2_map[users[1]["id"]] == -5000
    assert bal_v2["simplified_transfers"] == [
        {"from_user_id": users[1]["id"], "to_user_id": users[0]["id"], "amount_kurus": 5000}
    ]

    # Trying to reverse the original expense again returns 409 Conflict
    rev_again = client.post(
        f"/api/v1/groups/{group_id}/expenses/{expense_id}/reverse", headers=headers_list[0]
    )
    assert rev_again.status_code == 409


def test_get_balances_and_pending_settlements_count(
    client: TestClient, db_session: Session
) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 3)

    # User 0 pays 9000 kurus split equally across 3 members
    client.post(
        f"/api/v1/groups/{group_id}/expenses",
        json={
            "title": "Cab Ride",
            "total_amount_kurus": 9000,
            "paid_by_user_id": users[0]["id"],
            "split_type": "EQUAL",
            "participants": [
                {"user_id": users[0]["id"]},
                {"user_id": users[1]["id"]},
                {"user_id": users[2]["id"]},
            ],
        },
        headers=headers_list[0],
    )

    # Insert a PENDING settlement directly in DB to check pending_settlements_count
    pending_settlement = Settlement(
        group_id=group_id,
        from_user_id=users[1]["id"],
        to_user_id=users[0]["id"],
        amount_kurus=3000,
        status="PENDING",
    )
    db_session.add(pending_settlement)
    db_session.commit()

    resp = client.get(f"/api/v1/groups/{group_id}/balances", headers=headers_list[0])
    assert resp.status_code == 200
    data = resp.json()
    assert data["pending_settlements_count"] == 1

    bal_map = {m["user_id"]: m["net_balance_kurus"] for m in data["members"]}
    assert bal_map[users[0]["id"]] == 6000
    assert bal_map[users[1]["id"]] == -3000
    assert bal_map[users[2]["id"]] == -3000

    # PENDING settlement does NOT affect net balances or simplified transfers
    assert len(data["simplified_transfers"]) == 2


def test_leave_group_blocked_with_expense_and_allowed_after_reversal(client: TestClient) -> None:
    group_id, users, headers_list = setup_group_with_members(client, 2)

    # User 0 pays 4000 kurus split equally (2000 each)
    exp_resp = client.post(
        f"/api/v1/groups/{group_id}/expenses",
        json={
            "title": "Movie Tickets",
            "total_amount_kurus": 4000,
            "paid_by_user_id": users[0]["id"],
            "split_type": "EQUAL",
            "participants": [{"user_id": users[0]["id"]}, {"user_id": users[1]["id"]}],
        },
        headers=headers_list[0],
    )
    assert exp_resp.status_code == 201
    expense_id = exp_resp.json()["id"]

    # User 1 (debtor: -2000 kurus) tries to leave -> 409 Conflict
    leave_resp = client.delete(f"/api/v1/groups/{group_id}/members/me", headers=headers_list[1])
    assert leave_resp.status_code == 409
    assert "non-zero balance" in leave_resp.json()["detail"].lower()

    # User 0 reverses expense -> net balance resets to 0
    rev_resp = client.post(
        f"/api/v1/groups/{group_id}/expenses/{expense_id}/reverse", headers=headers_list[0]
    )
    assert rev_resp.status_code == 201

    # Now User 1 can leave cleanly -> 204 No Content
    leave_again = client.delete(f"/api/v1/groups/{group_id}/members/me", headers=headers_list[1])
    assert leave_again.status_code == 204
