from __future__ import annotations

from datetime import timedelta

from app.db import get_db
from app.routes.auth_routes import _hash_token
from app.utils.helpers import now_utc
from tests.conftest import headers, login


def test_login_for_each_role(client):
    for email, role in [
        ("faculty@college.edu", "faculty"),
        ("hod@college.edu", "hod"),
        ("admin@college.edu", "admin"),
    ]:
        response = client.post(
            "/api/auth/login", json={"identifier": email, "password": "Demo@123"}
        )
        assert response.status_code == 200
        payload = response.get_json()
        assert payload["token"]
        assert payload["user"]["role"] == role
        assert "password" not in payload["user"]
        assert "password_hash" not in payload["user"]


def test_login_by_employee_id_and_invalid_credentials(client):
    response = client.post(
        "/api/auth/login", json={"identifier": "fac101", "password": "Demo@123"}
    )
    assert response.status_code == 200
    assert response.get_json()["user"]["employeeId"] == "FAC101"

    response = client.post(
        "/api/auth/login", json={"identifier": "faculty@college.edu", "password": "wrong"}
    )
    assert response.status_code == 401
    assert "Invalid" in response.get_json()["message"]


def test_inactive_account_cannot_log_in(client, app):
    with app.app_context():
        get_db().users.update_one(
            {"email": "faculty@college.edu"}, {"$set": {"is_active": False}}
        )
    response = client.post(
        "/api/auth/login", json={"identifier": "faculty@college.edu", "password": "Demo@123"}
    )
    assert response.status_code == 403


def test_registration_and_duplicate(client):
    payload = {
        "name": "New Faculty",
        "employeeId": "fac900",
        "email": "new.faculty@college.edu",
        "phone": "+91 90000 00000",
        "department": "Computer Science and Engineering",
        "designation": "Assistant Professor",
        "password": "StrongPass123",
    }
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201
    assert response.get_json()["success"] is True

    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 409

    payload["email"] = "other@college.edu"
    payload["employeeId"] = "FAC901"
    payload["department"] = "Unknown Department"
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 400

    response = client.post(
        "/api/auth/login",
        json={"identifier": "new.faculty@college.edu", "password": "StrongPass123"},
    )
    assert response.status_code == 200


def test_registration_respects_self_registration_setting(client, app):
    with app.app_context():
        get_db().system_settings.update_one(
            {"_id": "global"}, {"$set": {"allow_self_registration": False}}
        )
    response = client.post(
        "/api/auth/register",
        json={
            "name": "Blocked User",
            "employeeId": "FAC902",
            "email": "blocked@college.edu",
            "department": "Computer Science and Engineering",
            "designation": "Assistant Professor",
            "password": "StrongPass123",
        },
    )
    assert response.status_code == 403


def test_me_and_logout_blocklist(client, faculty_headers):
    response = client.get("/api/auth/me", headers=faculty_headers)
    assert response.status_code == 200
    assert response.get_json()["email"] == "faculty@college.edu"

    response = client.post("/api/auth/logout", headers=faculty_headers, json={})
    assert response.status_code == 200

    response = client.get("/api/auth/me", headers=faculty_headers)
    assert response.status_code == 401


def test_change_password(client, faculty_headers):
    response = client.post(
        "/api/auth/change-password",
        headers=faculty_headers,
        json={"oldPassword": "wrong", "newPassword": "NewStrongPass123"},
    )
    assert response.status_code == 400

    response = client.post(
        "/api/auth/change-password",
        headers=faculty_headers,
        json={"oldPassword": "Demo@123", "newPassword": "NewStrongPass123"},
    )
    assert response.status_code == 200

    response = client.post(
        "/api/auth/login",
        json={"identifier": "faculty@college.edu", "password": "NewStrongPass123"},
    )
    assert response.status_code == 200


def test_password_reset_flow(client, app):
    with app.app_context():
        user = get_db().users.find_one({"email": "faculty@college.edu"})
        token = "known-reset-token"
        get_db().password_reset_tokens.insert_one(
            {
                "user_id": user["_id"],
                "token_hash": _hash_token(token),
                "expires_at": now_utc() + timedelta(minutes=30),
                "used": False,
                "created_at": now_utc(),
            }
        )

    response = client.post(
        "/api/auth/reset-password",
        json={"token": token, "newPassword": "ResetPass123"},
    )
    assert response.status_code == 200

    response = client.post(
        "/api/auth/reset-password",
        json={"token": token, "newPassword": "ResetPass123"},
    )
    assert response.status_code == 400

    response = client.post(
        "/api/auth/login",
        json={"identifier": "faculty@college.edu", "password": "ResetPass123"},
    )
    assert response.status_code == 200


def test_forgot_password_does_not_enumerate_accounts(client):
    for email in ["faculty@college.edu", "missing@college.edu"]:
        response = client.post("/api/auth/forgot-password", json={"email": email})
        assert response.status_code == 200
        assert "If the email exists" in response.get_json()["message"]
