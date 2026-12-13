import json
from typing import Any
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from app.api.deps import get_expense_parser
from app.application.parser_service import ExpenseDraft, SplitParticipantDraft
from app.domain.money import SplitType
from app.infrastructure.llm.http_llm_parser import HTTPLLMExpenseParser
from app.main import app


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


def setup_group_with_names(
    client: TestClient, names: list[str]
) -> tuple[int, list[dict[str, Any]], list[dict[str, str]]]:
    """Helper to create a group with members having specific display names."""
    users = []
    headers_list = []
    for i, name in enumerate(names):
        user, headers = create_authenticated_user(
            client, f"user_{i}_{abs(hash(name)) % 100000}@example.com", name
        )
        users.append(user)
        headers_list.append(headers)

    # First user creates the group
    group_resp = client.post(
        "/api/v1/groups", json={"name": "Parser Test Group"}, headers=headers_list[0]
    )
    assert group_resp.status_code == 201
    group_id = int(group_resp.json()["id"])

    # Generate invite
    invite_resp = client.post(f"/api/v1/groups/{group_id}/invites", headers=headers_list[0])
    assert invite_resp.status_code == 201
    code = invite_resp.json()["code"]

    # Other members join
    for i in range(1, len(names)):
        join_resp = client.post("/api/v1/groups/join", json={"code": code}, headers=headers_list[i])
        assert join_resp.status_code == 200

    return group_id, users, headers_list


def test_fallback_parser_basic_equal_split(client: TestClient) -> None:
    """Fallback parser parses 'Akşam yemeği 960 TL, Ali ve Veli eşit' into 96000 kuruş."""
    group_id, users, headers = setup_group_with_names(client, ["Ali", "Veli", "Ayşe"])
    ali_id = users[0]["id"]
    veli_id = users[1]["id"]

    resp = client.post(
        f"/api/v1/groups/{group_id}/expenses/parse",
        json={"text": "Akşam yemeği 960 TL, Ali ve Veli eşit"},
        headers=headers[0],
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["title"] == "Akşam yemeği"
    assert data["total_amount_kurus"] == 96000
    assert data["split_type"] == SplitType.EQUAL.value
    assert data["paid_by_user_id"] == ali_id
    assert data["parser_source"] == "fallback"
    assert data["warnings"] == []

    participants = data["participants"]
    assert len(participants) == 2
    part_user_ids = {p["user_id"] for p in participants}
    assert part_user_ids == {ali_id, veli_id}
    assert all(p["share_amount_kurus"] == 48000 for p in participants)


def test_fallback_parser_decimal_and_everyone(client: TestClient) -> None:
    """Fallback parser parses 'Market 640,50 TL herkes eşit' into 64050 kuruş across all members."""
    group_id, users, headers = setup_group_with_names(client, ["Ali", "Veli", "Ayşe"])

    resp = client.post(
        f"/api/v1/groups/{group_id}/expenses/parse",
        json={"text": "Market 640,50 TL herkes eşit"},
        headers=headers[0],
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["title"] == "Market"
    assert data["total_amount_kurus"] == 64050
    assert data["split_type"] == SplitType.EQUAL.value
    assert data["parser_source"] == "fallback"
    assert len(data["participants"]) == 3
    assert {p["user_id"] for p in data["participants"]} == {u["id"] for u in users}


def test_fallback_parser_exclusion(client: TestClient) -> None:
    """Fallback parser parses 'Kahve 300 TL Ayşe hariç' into 30000 kuruş excluding Ayşe."""
    group_id, users, headers = setup_group_with_names(client, ["Ali", "Veli", "Ayşe"])
    ali_id = users[0]["id"]
    veli_id = users[1]["id"]
    ayse_id = users[2]["id"]

    resp = client.post(
        f"/api/v1/groups/{group_id}/expenses/parse",
        json={"text": "Kahve 300 TL Ayşe hariç"},
        headers=headers[0],
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["title"] == "Kahve"
    assert data["total_amount_kurus"] == 30000
    assert data["split_type"] == SplitType.EQUAL.value
    assert data["parser_source"] == "fallback"

    part_user_ids = {p["user_id"] for p in data["participants"]}
    assert part_user_ids == {ali_id, veli_id}
    assert ayse_id not in part_user_ids


def test_fallback_parser_payer_extraction(client: TestClient) -> None:
    """Fallback parser parses 'Kira 12000 TL Ali ödedi' setting paid_by_user_id to Ali."""
    group_id, users, headers = setup_group_with_names(client, ["Ali", "Veli"])
    ali_id = users[0]["id"]

    # Veli calls parse, but text specifies 'Ali ödedi'
    resp = client.post(
        f"/api/v1/groups/{group_id}/expenses/parse",
        json={"text": "Kira 12000 TL Ali ödedi"},
        headers=headers[1],
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["title"] == "Kira"
    assert data["total_amount_kurus"] == 1200000
    assert data["paid_by_user_id"] == ali_id
    assert data["parser_source"] == "fallback"


def test_parse_does_not_persist_to_database(client: TestClient) -> None:
    """Calling /expenses/parse preview MUST NEVER write to expenses table."""
    group_id, _users, headers = setup_group_with_names(client, ["Ali", "Veli"])

    parse_resp = client.post(
        f"/api/v1/groups/{group_id}/expenses/parse",
        json={"text": "Taksi 450 TL, Ali ve Veli eşit"},
        headers=headers[0],
    )
    assert parse_resp.status_code == 200

    # Ensure expense ledger remains completely empty
    list_resp = client.get(f"/api/v1/groups/{group_id}/expenses", headers=headers[0])
    assert list_resp.status_code == 200
    assert list_resp.json() == []


def test_parse_forbidden_for_non_member(client: TestClient) -> None:
    """Non-active group members receive 403 Forbidden."""
    group_id, _users, _headers = setup_group_with_names(client, ["Ali", "Veli"])
    _stranger, stranger_headers = create_authenticated_user(
        client, "stranger@example.com", "Stranger"
    )

    resp = client.post(
        f"/api/v1/groups/{group_id}/expenses/parse",
        json={"text": "Akşam yemeği 960 TL"},
        headers=stranger_headers,
    )
    assert resp.status_code == 403
    assert resp.json()["detail"] == "Not an active member of this group"


def test_parse_llm_valid_json_response(client: TestClient) -> None:
    """When configured with LLM, valid JSON returns parser_source='llm'."""
    group_id, users, headers = setup_group_with_names(client, ["Ali", "Veli"])
    ali_id = users[0]["id"]
    veli_id = users[1]["id"]

    mock_parser = AsyncMock()
    mock_parser.parse.return_value = ExpenseDraft(
        title="Akşam yemeği",
        total_amount_kurus=96000,
        paid_by_user_id=ali_id,
        split_type=SplitType.EQUAL,
        participants=[
            SplitParticipantDraft(user_id=ali_id, display_name="Ali", share_amount_kurus=48000),
            SplitParticipantDraft(user_id=veli_id, display_name="Veli", share_amount_kurus=48000),
        ],
        warnings=[],
        parser_source="llm",
    )

    app.dependency_overrides[get_expense_parser] = lambda: mock_parser
    try:
        resp = client.post(
            f"/api/v1/groups/{group_id}/expenses/parse",
            json={"text": "Akşam yemeği 960 TL, Ali ve Veli eşit"},
            headers=headers[0],
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["parser_source"] == "llm"
        assert data["total_amount_kurus"] == 96000
        assert len(data["participants"]) == 2
        assert data["warnings"] == []
    finally:
        app.dependency_overrides.pop(get_expense_parser, None)


def test_http_llm_parser_invalid_json_falls_back_cleanly(client: TestClient) -> None:
    """Malformed LLM JSON output falls back to RuleBasedFallbackParser with a warning, not 500."""
    group_id, users, headers = setup_group_with_names(client, ["Ali", "Veli"])

    # Simulate LLM returning malformed non-JSON response
    mock_response = httpx.Response(
        status_code=200,
        text="This is not valid JSON at all: {broken...",
        request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"),
    )

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_response

        adapter = HTTPLLMExpenseParser(
            provider="openai",
            api_key="sk-test-key",
            model="gpt-4o-mini",
        )
        app.dependency_overrides[get_expense_parser] = lambda: adapter
        try:
            resp = client.post(
                f"/api/v1/groups/{group_id}/expenses/parse",
                json={"text": "Akşam yemeği 960 TL, Ali ve Veli eşit"},
                headers=headers[0],
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["parser_source"] == "fallback"
            assert data["total_amount_kurus"] == 96000
            assert any("invalid JSON" in w or "JSON" in w for w in data["warnings"])
        finally:
            app.dependency_overrides.pop(get_expense_parser, None)


def test_http_llm_parser_http_timeout_falls_back_cleanly(client: TestClient) -> None:
    """HTTP timeout falls back cleanly to RuleBasedFallbackParser with warning."""
    group_id, users, headers = setup_group_with_names(client, ["Ali", "Veli"])

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.side_effect = httpx.TimeoutException("Connection timed out")

        adapter = HTTPLLMExpenseParser(
            provider="openai",
            api_key="sk-test-key",
            model="gpt-4o-mini",
        )
        app.dependency_overrides[get_expense_parser] = lambda: adapter
        try:
            resp = client.post(
                f"/api/v1/groups/{group_id}/expenses/parse",
                json={"text": "Akşam yemeği 960 TL, Ali ve Veli eşit"},
                headers=headers[0],
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["parser_source"] == "fallback"
            assert data["total_amount_kurus"] == 96000
            assert any("timed out" in w or "failed" in w.lower() for w in data["warnings"])
        finally:
            app.dependency_overrides.pop(get_expense_parser, None)


def test_http_llm_parser_reconciles_share_mismatch_warning(client: TestClient) -> None:
    """Mismatched share sum against total_amount_kurus produces a warning."""
    group_id, users, headers = setup_group_with_names(client, ["Ali", "Veli"])
    ali_id = users[0]["id"]
    veli_id = users[1]["id"]

    content_dict = {
        "title": "Akşam yemeği",
        "total_amount_kurus": 100000,
        "paid_by_user_id": ali_id,
        "split_type": "EXACT",
        "participants": [
            {"user_id": ali_id, "display_name": "Ali", "share_amount_kurus": 40000},
            {"user_id": veli_id, "display_name": "Veli", "share_amount_kurus": 40000},
        ],
    }
    llm_payload = {"choices": [{"message": {"content": json.dumps(content_dict)}}]}
    mock_response = httpx.Response(
        status_code=200,
        json=llm_payload,
        request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"),
    )

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_response

        adapter = HTTPLLMExpenseParser(
            provider="openai",
            api_key="sk-test-key",
            model="gpt-4o-mini",
        )
        app.dependency_overrides[get_expense_parser] = lambda: adapter
        try:
            resp = client.post(
                f"/api/v1/groups/{group_id}/expenses/parse",
                json={"text": "Akşam yemeği 1000 TL, Ali 400 Veli 400"},
                headers=headers[0],
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["parser_source"] == "llm"
            assert data["total_amount_kurus"] == 100000
            assert any(
                "match" in w.lower() or "sum" in w.lower() or "mismatch" in w.lower()
                for w in data["warnings"]
            )
        finally:
            app.dependency_overrides.pop(get_expense_parser, None)


def test_http_llm_parser_reconciles_unknown_member_warning(client: TestClient) -> None:
    """Unknown member name returned by LLM sets user_id=None and emits a warning."""
    group_id, users, headers = setup_group_with_names(client, ["Ali", "Veli"])
    ali_id = users[0]["id"]

    content_dict = {
        "title": "Akşam yemeği",
        "total_amount_kurus": 100000,
        "paid_by_user_id": ali_id,
        "split_type": "EQUAL",
        "participants": [
            {"user_id": ali_id, "display_name": "Ali", "share_amount_kurus": 50000},
            {"user_id": 99999, "display_name": "BilinmeyenAdam", "share_amount_kurus": 50000},
        ],
    }
    llm_payload = {"choices": [{"message": {"content": json.dumps(content_dict)}}]}
    mock_response = httpx.Response(
        status_code=200,
        json=llm_payload,
        request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"),
    )

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_response

        adapter = HTTPLLMExpenseParser(
            provider="openai",
            api_key="sk-test-key",
            model="gpt-4o-mini",
        )
        app.dependency_overrides[get_expense_parser] = lambda: adapter
        try:
            resp = client.post(
                f"/api/v1/groups/{group_id}/expenses/parse",
                json={"text": "Akşam yemeği 1000 TL, Ali ve BilinmeyenAdam eşit"},
                headers=headers[0],
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["parser_source"] == "llm"
            unknown_parts = [p for p in data["participants"] if p["user_id"] is None]
            assert len(unknown_parts) == 1
            assert unknown_parts[0]["display_name"] == "BilinmeyenAdam"
            assert any(
                "unknown" in w.lower() or "bilinmeyen" in w.lower() or "not" in w.lower()
                for w in data["warnings"]
            )
        finally:
            app.dependency_overrides.pop(get_expense_parser, None)


def test_parse_empty_text_returns_422(client: TestClient) -> None:
    """Whitespace-only parse text fails validation with 422."""
    group_id, _users, headers = setup_group_with_names(client, ["Ali", "Veli"])

    resp = client.post(
        f"/api/v1/groups/{group_id}/expenses/parse",
        json={"text": "   "},
        headers=headers[0],
    )
    assert resp.status_code == 422


def test_fallback_parser_turkish_characters_case_insensitive(client: TestClient) -> None:
    """Fallback parser cleanly matches Turkish characters (Ş, İ, ç, ö, ü, ğ) case-insensitively."""
    group_id, users, headers = setup_group_with_names(client, ["Şule", "İsmail", "Çağla"])
    sule_id = users[0]["id"]
    ismail_id = users[1]["id"]
    cagla_id = users[2]["id"]

    # Lowercase with ASCII equivalents (sule ve ismail esit)
    resp = client.post(
        f"/api/v1/groups/{group_id}/expenses/parse",
        json={"text": "Kahvaltı 450 TL, sule ve ismail esit"},
        headers=headers[0],
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["title"] == "Kahvaltı"
    assert data["total_amount_kurus"] == 45000
    participant_ids = {p["user_id"] for p in data["participants"]}
    assert participant_ids == {sule_id, ismail_id}
    assert cagla_id not in participant_ids

    # Mixed Turkish exclusion
    resp2 = client.post(
        f"/api/v1/groups/{group_id}/expenses/parse",
        json={"text": "Müze 600 TL Çağla hariç"},
        headers=headers[0],
    )
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert data2["title"] == "Müze"
    assert data2["total_amount_kurus"] == 60000
    part_ids2 = {p["user_id"] for p in data2["participants"]}
    assert part_ids2 == {sule_id, ismail_id}
    assert cagla_id not in part_ids2


def test_http_llm_parser_gemini_format(client: TestClient) -> None:
    """Gemini provider responses with candidates format are parsed correctly."""
    group_id, users, headers = setup_group_with_names(client, ["Ali", "Veli"])
    ali_id = users[0]["id"]
    veli_id = users[1]["id"]

    gemini_payload = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": json.dumps(
                                {
                                    "title": "Gemini Yemeği",
                                    "total_amount_kurus": 80000,
                                    "paid_by_user_id": ali_id,
                                    "split_type": "EQUAL",
                                    "participants": [
                                        {
                                            "user_id": ali_id,
                                            "display_name": "Ali",
                                            "share_amount_kurus": 40000,
                                        },
                                        {
                                            "user_id": veli_id,
                                            "display_name": "Veli",
                                            "share_amount_kurus": 40000,
                                        },
                                    ],
                                }
                            )
                        }
                    ]
                }
            }
        ]
    }
    mock_response = httpx.Response(
        status_code=200,
        json=gemini_payload,
        request=httpx.Request(
            "POST",
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent",
        ),
    )

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_response

        adapter = HTTPLLMExpenseParser(
            provider="gemini",
            api_key="gemini-test-key",
            model="gemini-1.5-flash",
        )
        app.dependency_overrides[get_expense_parser] = lambda: adapter
        try:
            resp = client.post(
                f"/api/v1/groups/{group_id}/expenses/parse",
                json={"text": "Gemini Yemeği 800 TL"},
                headers=headers[0],
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["parser_source"] == "llm"
            assert data["title"] == "Gemini Yemeği"
            assert data["total_amount_kurus"] == 80000
            assert len(data["participants"]) == 2
        finally:
            app.dependency_overrides.pop(get_expense_parser, None)


def test_http_llm_parser_missing_api_key_falls_back(client: TestClient) -> None:
    """Missing API key immediately falls back with informative warning."""
    group_id, users, headers = setup_group_with_names(client, ["Ali", "Veli"])

    adapter = HTTPLLMExpenseParser(
        provider="openai",
        api_key="",  # empty api key
    )
    app.dependency_overrides[get_expense_parser] = lambda: adapter
    try:
        resp = client.post(
            f"/api/v1/groups/{group_id}/expenses/parse",
            json={"text": "Akşam yemeği 960 TL, Ali ve Veli eşit"},
            headers=headers[0],
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["parser_source"] == "fallback"
        assert data["total_amount_kurus"] == 96000
        assert any("api key" in w.lower() for w in data["warnings"])
    finally:
        app.dependency_overrides.pop(get_expense_parser, None)


def test_http_llm_parser_percentage_mismatch_warning(client: TestClient) -> None:
    """Percentage split sum not totaling 10000 bps produces warning."""
    group_id, users, headers = setup_group_with_names(client, ["Ali", "Veli"])
    ali_id = users[0]["id"]
    veli_id = users[1]["id"]

    llm_payload = {
        "choices": [
            {
                "message": {
                    "content": json.dumps(
                        {
                            "title": "Oranlı Harcama",
                            "total_amount_kurus": 50000,
                            "paid_by_user_id": ali_id,
                            "split_type": "PERCENTAGE",
                            "participants": [
                                {"user_id": ali_id, "display_name": "Ali", "percentage_bps": 4000},
                                {
                                    "user_id": veli_id,
                                    "display_name": "Veli",
                                    "percentage_bps": 4000,
                                },  # total 8000 bps
                            ],
                        }
                    )
                }
            }
        ]
    }
    mock_response = httpx.Response(
        status_code=200,
        json=llm_payload,
        request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"),
    )

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_response

        adapter = HTTPLLMExpenseParser(
            provider="openai",
            api_key="sk-test-key",
            model="gpt-4o-mini",
        )
        app.dependency_overrides[get_expense_parser] = lambda: adapter
        try:
            resp = client.post(
                f"/api/v1/groups/{group_id}/expenses/parse",
                json={"text": "Oranlı Harcama 500 TL"},
                headers=headers[0],
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["parser_source"] == "llm"
            assert any("100.00%" in w or "bps" in w.lower() for w in data["warnings"])
        finally:
            app.dependency_overrides.pop(get_expense_parser, None)


def test_fallback_parser_exclusion_with_prior_member_names(client: TestClient) -> None:
    """Fallback parser does not greedily exclude members mentioned prior to the exclusion clause."""
    group_id, users, headers = setup_group_with_names(client, ["Ali", "Veli", "Ayşe"])
    ali_id = users[0]["id"]
    veli_id = users[1]["id"]
    ayse_id = users[2]["id"]

    # Case 1: Participants mentioned prior to exclusion
    resp1 = client.post(
        f"/api/v1/groups/{group_id}/expenses/parse",
        json={"text": "Akşam yemeği 900 TL Ali ve Veli eşit, Ayşe hariç"},
        headers=headers[0],
    )
    assert resp1.status_code == 200
    data1 = resp1.json()
    assert data1["title"] == "Akşam yemeği"
    assert data1["total_amount_kurus"] == 90000
    assert data1["parser_source"] == "fallback"
    part_ids1 = {p["user_id"] for p in data1["participants"]}
    assert part_ids1 == {ali_id, veli_id}
    assert ayse_id not in part_ids1
    assert all(p["share_amount_kurus"] == 45000 for p in data1["participants"])

    # Case 2: Payer mentioned prior to exclusion
    resp2 = client.post(
        f"/api/v1/groups/{group_id}/expenses/parse",
        json={"text": "Akşam yemeği 900 TL Ali ödedi, Ayşe hariç"},
        headers=headers[0],
    )
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert data2["title"] == "Akşam yemeği"
    assert data2["total_amount_kurus"] == 90000
    assert data2["paid_by_user_id"] == ali_id
    assert data2["parser_source"] == "fallback"
    part_ids2 = {p["user_id"] for p in data2["participants"]}
    assert part_ids2 == {ali_id, veli_id}
    assert ayse_id not in part_ids2
