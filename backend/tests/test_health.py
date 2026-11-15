from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint_returns_ok() -> None:
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_cors_headers_present_for_allowed_origin() -> None:
    client = TestClient(app)
    response = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert response.headers.get("access-control-allow-credentials") == "true"


def test_cors_headers_not_present_for_disallowed_origin() -> None:
    client = TestClient(app)
    response = client.get("/health", headers={"Origin": "http://malicious-site.example.com"})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
