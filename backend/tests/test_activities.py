from __future__ import annotations

from tests.conftest import headers


def _activity_payload(year_label, **overrides):
    payload = {
        "categoryKey": "cat3",
        "academicYear": year_label,
        "title": "Test publication on explainable AI",
        "activityType": "Research Publications",
        "details": "Peer-reviewed journal article.",
        "activityDate": "2026-08-15",
        "durationOrUnits": 1,
        "publicationType": "Journal Article",
        "journalOrPublisher": "Elsevier",
        "impactFactor": "1.2",
        "authorCount": 1,
        "authorshipRole": "Sole Author",
    }
    payload.update(overrides)
    return payload


def test_create_and_list_activities(client, faculty_headers, year_label):
    created = client.post(
        "/api/activities", headers=faculty_headers, json=_activity_payload(year_label)
    )
    assert created.status_code == 201, created.get_json()
    activity = created.get_json()["data"]
    assert activity["title"] == "Test publication on explainable AI"
    assert activity["categoryKey"] == "cat3"
    assert activity["academicYear"] == year_label
    assert activity["status"] == "Draft"
    assert activity["publicationType"] == "Journal Article"

    listed = client.get("/api/activities", headers=faculty_headers)
    assert listed.status_code == 200
    assert any(item["id"] == activity["id"] for item in listed.get_json())

    filtered = client.get(
        "/api/activities?status=Draft&category=cat3", headers=faculty_headers
    )
    assert filtered.status_code == 200
    assert all(item["status"] == "Draft" for item in filtered.get_json())

    searched = client.get("/api/activities?search=explainable", headers=faculty_headers)
    assert searched.status_code == 200
    assert any(item["id"] == activity["id"] for item in searched.get_json())

    empty = client.get("/api/activities?status=Rejected", headers=faculty_headers)
    assert empty.status_code == 200
    assert all(item["status"] == "Rejected" for item in empty.get_json())


def test_create_activity_validation(client, faculty_headers, year_label):
    response = client.post(
        "/api/activities",
        headers=faculty_headers,
        json=_activity_payload(year_label, title=""),
    )
    assert response.status_code == 422

    response = client.post(
        "/api/activities",
        headers=faculty_headers,
        json=_activity_payload(year_label, categoryKey="cat9"),
    )
    assert response.status_code == 422

    response = client.post(
        "/api/activities",
        headers=faculty_headers,
        json=_activity_payload(year_label, activityType=""),
    )
    assert response.status_code == 422

    response = client.post(
        "/api/activities",
        headers=faculty_headers,
        json=_activity_payload(year_label, status="Approved"),
    )
    assert response.status_code == 422


def test_update_and_delete_only_editable_activities(client, faculty_headers, year_label):
    created = client.post(
        "/api/activities", headers=faculty_headers, json=_activity_payload(year_label)
    ).get_json()["data"]
    activity_id = created["id"]

    updated = client.put(
        f"/api/activities/{activity_id}",
        headers=faculty_headers,
        json=_activity_payload(year_label, title="Revised title", durationOrUnits=2),
    )
    assert updated.status_code == 200
    assert updated.get_json()["data"]["title"] == "Revised title"
    assert updated.get_json()["data"]["duration_or_units"] == 2
    assert updated.get_json()["data"]["status"] == "Draft"

    submitted = client.post(
        f"/api/activities/{activity_id}/submit", headers=faculty_headers, json={}
    )
    assert submitted.status_code == 200
    assert submitted.get_json()["data"]["status"] == "Pending"

    blocked = client.put(
        f"/api/activities/{activity_id}",
        headers=faculty_headers,
        json=_activity_payload(year_label, title="Cannot edit"),
    )
    assert blocked.status_code == 409

    blocked = client.delete(f"/api/activities/{activity_id}", headers=faculty_headers)
    assert blocked.status_code == 409

    second = client.post(
        "/api/activities",
        headers=faculty_headers,
        json=_activity_payload(year_label, title="Delete me"),
    ).get_json()["data"]
    deleted = client.delete(f"/api/activities/{second['id']}", headers=faculty_headers)
    assert deleted.status_code == 200
    missing = client.get(f"/api/activities/{second['id']}", headers=faculty_headers)
    assert missing.status_code == 404


def test_hod_verification_flow(client, faculty_headers, hod_headers, year_label):
    activity = client.post(
        "/api/activities",
        headers=faculty_headers,
        json=_activity_payload(year_label, status="Pending", title="Verify me"),
    ).get_json()["data"]

    pending = client.get(
        "/api/hod/verifications?status=Pending", headers=hod_headers
    )
    assert pending.status_code == 200
    assert any(item["id"] == activity["id"] for item in pending.get_json())

    rejected = client.post(
        f"/api/hod/activities/{activity['id']}/verify",
        headers=hod_headers,
        json={"status": "Rejected"},
    )
    assert rejected.status_code == 422

    approved = client.post(
        f"/api/hod/activities/{activity['id']}/verify",
        headers=hod_headers,
        json={"status": "Approved", "remarks": "Evidence verified."},
    )
    assert approved.status_code == 200
    assert approved.get_json()["data"]["status"] == "Approved"
    assert approved.get_json()["data"]["hod_remarks"] == "Evidence verified."

    again = client.post(
        f"/api/hod/activities/{activity['id']}/verify",
        headers=hod_headers,
        json={"status": "Rejected", "remarks": "Changed mind"},
    )
    assert again.status_code == 409


def test_rejected_activity_can_be_revised_and_resubmitted(
    client, faculty_headers, hod_headers, year_label
):
    activity = client.post(
        "/api/activities",
        headers=faculty_headers,
        json=_activity_payload(year_label, status="Pending"),
    ).get_json()["data"]

    rejected = client.post(
        f"/api/hod/activities/{activity['id']}/verify",
        headers=hod_headers,
        json={"status": "Rejected", "remarks": "Attach the acceptance letter."},
    )
    assert rejected.status_code == 200
    assert rejected.get_json()["data"]["status"] == "Rejected"

    revised = client.put(
        f"/api/activities/{activity['id']}",
        headers=faculty_headers,
        json=_activity_payload(year_label, details="Acceptance letter attached."),
    )
    assert revised.status_code == 200
    assert revised.get_json()["data"]["status"] == "Rejected"

    resubmitted = client.post(
        f"/api/activities/{activity['id']}/submit", headers=faculty_headers, json={}
    )
    assert resubmitted.status_code == 200
    assert resubmitted.get_json()["data"]["status"] == "Pending"


def test_activity_ownership_and_cross_department_guard(
    client, faculty_headers, hod_headers, year_label
):
    activity = client.post(
        "/api/activities", headers=faculty_headers, json=_activity_payload(year_label)
    ).get_json()["data"]

    other_headers = headers(client, "faculty2@college.edu")
    response = client.get(f"/api/activities/{activity['id']}", headers=other_headers)
    assert response.status_code == 404
    response = client.delete(f"/api/activities/{activity['id']}", headers=other_headers)
    assert response.status_code == 404

    ece_headers = headers(client, "faculty3@college.edu")
    external = client.post(
        "/api/activities",
        headers=ece_headers,
        json=_activity_payload(year_label, title="ECE activity", status="Pending"),
    ).get_json()["data"]
    response = client.post(
        f"/api/hod/activities/{external['id']}/verify",
        headers=hod_headers,
        json={"status": "Approved", "remarks": "Not my department"},
    )
    assert response.status_code == 403

    response = client.get("/api/activities/not-an-object-id", headers=faculty_headers)
    assert response.status_code == 422
