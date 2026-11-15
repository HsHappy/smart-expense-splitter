import pytest
from fastapi.testclient import TestClient


def test_register_login_and_fetch_me(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "ali@example.com", "display_name": "Ali", "password": "Password123!"},
    )
    assert reg.status_code == 201
    reg_data = reg.json()
    assert reg_data["email"] == "ali@example.com"
    assert reg_data["display_name"] == "Ali"
    assert "password_hash" not in reg_data
    assert "id" in reg_data

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "ali@example.com", "password": "Password123!"},
    )
    assert login.status_code == 200
    login_data = login.json()
    assert "access_token" in login_data
    assert login_data["token_type"].lower() == "bearer"
    token = login_data["access_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    me_data = me.json()
    assert me_data["email"] == "ali@example.com"
    assert me_data["display_name"] == "Ali"
    assert me_data["id"] == reg_data["id"]
    assert "password_hash" not in me_data


def test_register_duplicate_email_returns_409(client: TestClient) -> None:
    first_resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "duplicate@example.com",
            "display_name": "First",
            "password": "Password123!",
        },
    )
    assert first_resp.status_code == 201

    second_resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "duplicate@example.com",
            "display_name": "Second",
            "password": "Password123!",
        },
    )
    assert second_resp.status_code == 409
    assert "already registered" in second_resp.json()["detail"].lower()


def test_register_handles_concurrent_race_condition_integrity_error(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sqlalchemy.exc import IntegrityError
    from sqlalchemy.orm import Session

    def fake_commit_with_integrity_error(self: Session) -> None:
        raise IntegrityError(
            statement="INSERT INTO users ...",
            params={},
            orig=Exception("duplicate key value violates unique constraint"),
        )

    monkeypatch.setattr(Session, "commit", fake_commit_with_integrity_error)

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "race@example.com",
            "display_name": "Racer",
            "password": "Password123!",
        },
    )
    assert reg.status_code == 409
    assert "already registered" in reg.json()["detail"].lower()


def test_login_wrong_password_returns_401(client: TestClient) -> None:
    client.post(
        "/api/v1/auth/register",
        json={"email": "wrongpwd@example.com", "display_name": "User", "password": "Password123!"},
    )

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "wrongpwd@example.com", "password": "WrongPassword!"},
    )
    assert login_resp.status_code == 401
    assert "invalid" in login_resp.json()["detail"].lower()


def test_login_nonexistent_email_returns_401(client: TestClient) -> None:
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "Password123!"},
    )
    assert login_resp.status_code == 401
    assert "invalid" in login_resp.json()["detail"].lower()


def test_me_without_token_returns_401(client: TestClient) -> None:
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401


def test_me_with_invalid_token_returns_401(client: TestClient) -> None:
    resp = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid.token.payload"})
    assert resp.status_code == 401


def test_register_invalid_email_or_short_password_returns_422(client: TestClient) -> None:
    bad_email = client.post(
        "/api/v1/auth/register",
        json={"email": "invalid-email", "display_name": "Test", "password": "Password123!"},
    )
    assert bad_email.status_code == 422

    short_pwd = client.post(
        "/api/v1/auth/register",
        json={"email": "valid@example.com", "display_name": "Test", "password": "short"},
    )
    assert short_pwd.status_code == 422


def test_login_invalid_email_format_returns_422(client: TestClient) -> None:
    bad_email = client.post(
        "/api/v1/auth/login",
        json={"email": "not-an-email", "password": "Password123!"},
    )
    assert bad_email.status_code == 422


def test_me_with_token_for_nonexistent_user_returns_401(client: TestClient) -> None:
    from app.infrastructure.security import create_access_token

    ghost_token = create_access_token(subject=999999)
    resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {ghost_token}"})
    assert resp.status_code == 401
    assert "user not found" in resp.json()["detail"].lower()


def test_session_and_deps_generator() -> None:
    from app.api.deps import get_db
    from app.infrastructure.db.session import get_session

    db_gen = get_db()
    session = next(db_gen)
    assert session is not None
    try:
        next(db_gen)
    except StopIteration:
        pass

    sess_gen = get_session()
    sess = next(sess_gen)
    assert sess is not None
    try:
        next(sess_gen)
    except StopIteration:
        pass
