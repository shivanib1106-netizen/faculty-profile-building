from __future__ import annotations

from datetime import timedelta

from flask_jwt_extended import create_access_token

from app.db import get_db
from tests.conftest import headers

PROTECTED_ENDPOINTS = [
    ("get", "/api/faculty/profile"),
    ("get", "/api/faculty/dashboard/summary"),
    ("get", "/api/activities"),
    ("get", "/api/documents"),
    ("get", "/api/scores"),
    ("get", "/api/scores/history"),
    ("get", "/api/hod/summary"),
    ("get", "/api/admin/metrics"),
    ("get", "/api/admin/users"),
    ("get", "/api/reports/preview"),
    ("get", "/api/notifications"),
    ("get", "/api/academic-years"),
]


def test_missing_and_invalid_tokens(client):
    for method, path in PROTECTED_ENDPOINTS:
        response = getattr(client, method)(path)
        assert response.status_code == 401, path
        assert response.get_json()["success"] is False

        response = getattr(client, method)(
            path, headers={"Authorization": "Bearer invalid-token"}
        )
        assert response.status_code == 401, path

    response = client.get(
        "/api/faculty/profile", headers={"Authorization": "Token abc"}
    )
    assert response.status_code == 401


def test_expired_token(client, app):
    with app.app_context():
        user = get_db().users.find_one({"email": "faculty@college.edu"})
        token = create_access_token(
            identity=str(user["_id"]), expires_delta=timedelta(seconds=-5)
        )
    response = client.get(
        "/api/faculty/profile", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401
    assert "expired" in response.get_json()["message"].lower()


def test_role_guards(client, faculty_headers, hod_headers, admin_headers):
    matrix = [
        (faculty_headers, "/api/hod/summary"),
        (faculty_headers, "/api/admin/metrics"),
        (hod_headers, "/api/faculty/profile"),
        (hod_headers, "/api/admin/metrics"),
        (admin_headers, "/api/faculty/profile"),
        (admin_headers, "/api/hod/summary"),
        (admin_headers, "/api/reports/preview"),
        (hod_headers, "/api/reports/preview"),
    ]
    for token_headers, path in matrix:
        response = client.get(path, headers=token_headers)
        assert response.status_code == 403, (path, response.get_json())

    assert client.get("/api/hod/summary", headers=hod_headers).status_code == 200
    assert client.get("/api/admin/metrics", headers=admin_headers).status_code == 200
    assert client.get("/api/documents", headers=hod_headers).status_code == 200
    assert client.get("/api/notifications", headers=admin_headers).status_code == 200


def test_deactivated_user_token_is_rejected(client, faculty_headers, app):
    with app.app_context():
        get_db().users.update_one(
            {"email": "faculty@college.edu"}, {"$set": {"is_active": False}}
        )
    response = client.get("/api/faculty/profile", headers=faculty_headers)
    assert response.status_code == 401


def test_responses_never_expose_password_hashes(client, faculty_headers, admin_headers, hod_headers):
    responses = [
        client.get("/api/auth/me", headers=faculty_headers),
        client.get("/api/admin/users", headers=admin_headers),
        client.get("/api/hod/faculty", headers=hod_headers),
    ]
    for response in responses:
        assert response.status_code == 200
        body = response.get_data(as_text=True)
        assert "password_hash" not in body
        assert "passwordHash" not in body
        assert '"password"' not in body


def test_profile_update_cannot_escalate_privileges(client, faculty_headers):
    response = client.put(
        "/api/faculty/profile/personal",
        headers=faculty_headers,
        json={
            "fullName": "Dr. Ramesh Sharma",
            "role": "admin",
            "is_active": False,
            "employeeId": "HACKED",
            "departmentId": "000000000000000000000000",
        },
    )
    assert response.status_code == 422

    response = client.put(
        "/api/faculty/profile/personal",
        headers=faculty_headers,
        json={
            "fullName": "Dr. Ramesh Sharma",
            "role": "admin",
            "is_active": False,
        },
    )
    assert response.status_code == 200

    me = client.get("/api/auth/me", headers=faculty_headers).get_json()
    assert me["role"] == "faculty"
    assert me["status"] == "active"
    assert me["employeeId"] == "FAC101"


def test_invalid_object_ids_return_validation_errors(client, faculty_headers):
    for path in [
        "/api/activities/not-an-id",
        "/api/documents/not-an-id/download",
        "/api/scores/history/not-an-id",
    ]:
        response = client.get(path, headers=faculty_headers)
        assert response.status_code == 422, path
        assert response.get_json()["success"] is False
