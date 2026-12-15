"""Tests for the unauthenticated health and database-readiness endpoints."""
from __future__ import annotations

EXPECTED_HEALTH = {"status": "healthy", "service": "Faculty Profile Builder API"}


class _BrokenAdmin:
    def command(self, _name):
        raise RuntimeError("simulated MongoDB outage")


class _BrokenClient:
    admin = _BrokenAdmin()


def _simulate_database_outage(app, monkeypatch):
    monkeypatch.setitem(app.extensions, "mongo_client", _BrokenClient())


def test_health_returns_expected_json_without_authentication(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.is_json
    assert response.get_json() == EXPECTED_HEALTH
    assert response.headers["Cache-Control"] == "no-store"


def test_health_does_not_expose_internal_details(client):
    body = client.get("/health").get_data(as_text=True).lower()
    for forbidden in (
        "database",
        "mongodb",
        "faculty_profile_builder",
        "password",
        "secret",
        "token",
        "127.0.0.1",
    ):
        assert forbidden not in body


def test_health_stays_200_when_database_is_unavailable(app, client, monkeypatch):
    _simulate_database_outage(app, monkeypatch)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == EXPECTED_HEALTH


def test_readiness_reports_connected_database_without_authentication(client):
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.is_json
    assert response.get_json() == {"status": "ready", "database": "connected"}
    assert response.headers["Cache-Control"] == "no-store"


def test_readiness_returns_503_when_database_is_unavailable(app, client, monkeypatch):
    _simulate_database_outage(app, monkeypatch)
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.is_json
    assert response.get_json() == {"status": "not_ready", "database": "disconnected"}


def test_health_rejects_unsupported_methods(client):
    response = client.post("/health")
    assert response.status_code == 405
    assert response.is_json
    assert response.get_json()["success"] is False


def test_existing_protected_routes_still_require_authentication(client):
    assert client.get("/api/faculty/profile").status_code == 401
    assert client.get("/api/admin/metrics").status_code == 401
