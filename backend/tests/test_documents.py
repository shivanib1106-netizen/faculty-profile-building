from __future__ import annotations

from io import BytesIO

from tests.conftest import headers

PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"


def _upload(client, headers_, *, filename="evidence.pdf", content=PDF_BYTES, **fields):
    data = {
        "title": fields.pop("title", "Evidence document"),
        "category": fields.pop("category", "Research Publication"),
        "file": (BytesIO(content), filename),
    }
    data.update(fields)
    return client.post(
        "/api/documents/upload",
        headers=headers_,
        data=data,
        content_type="multipart/form-data",
    )


def test_upload_list_download_delete(client, faculty_headers):
    response = _upload(client, faculty_headers)
    assert response.status_code == 201, response.get_json()
    document = response.get_json()["data"]
    assert document["fileName"] == "evidence.pdf"
    assert document["fileType"] == "application/pdf"
    assert document["verification_status"] == "Pending"
    assert document["downloadUrl"].endswith("/download")
    document_id = document["id"]

    listed = client.get("/api/documents", headers=faculty_headers)
    assert listed.status_code == 200
    assert document_id in [item["id"] for item in listed.get_json()]

    download = client.get(
        f"/api/documents/{document_id}/download", headers=faculty_headers
    )
    assert download.status_code == 200
    assert download.mimetype == "application/pdf"
    assert download.data.startswith(b"%PDF")

    deleted = client.delete(f"/api/documents/{document_id}", headers=faculty_headers)
    assert deleted.status_code == 200
    missing = client.get(
        f"/api/documents/{document_id}/download", headers=faculty_headers
    )
    assert missing.status_code == 404


def test_upload_validates_type_and_content(client, faculty_headers):
    response = _upload(client, faculty_headers, filename="evidence.txt")
    assert response.status_code == 422
    assert "Unsupported file type" in response.get_json()["message"]

    response = _upload(client, faculty_headers, content=b"not really a pdf")
    assert response.status_code == 422
    assert "does not match" in response.get_json()["message"]

    response = _upload(client, faculty_headers, title="")
    assert response.status_code == 422

    response = _upload(client, faculty_headers, category="Unknown category")
    assert response.status_code == 422

    response = client.post(
        "/api/documents/upload",
        headers=faculty_headers,
        data={"title": "No file", "category": "Research Publication"},
        content_type="multipart/form-data",
    )
    assert response.status_code == 422


def test_upload_can_link_activity_and_delete_unlinks(
    client, faculty_headers, year_label
):
    activity = client.post(
        "/api/activities",
        headers=faculty_headers,
        json={
            "categoryKey": "cat3",
            "academicYear": year_label,
            "title": "Document-linked activity",
            "activityType": "Research Publications",
            "publicationType": "Journal Article",
        },
    ).get_json()["data"]

    response = _upload(client, faculty_headers, activityId=activity["id"])
    assert response.status_code == 201, response.get_json()
    document = response.get_json()["data"]
    assert document["activity_id"] == activity["id"]

    refreshed = client.get(
        f"/api/activities/{activity['id']}", headers=faculty_headers
    ).get_json()
    assert refreshed["documentId"] == document["id"]

    by_activity = client.get(
        f"/api/documents?activityId={activity['id']}", headers=faculty_headers
    )
    assert by_activity.status_code == 200
    assert len(by_activity.get_json()) == 1

    linked = _upload(
        client,
        faculty_headers,
        title="Wrong activity link",
        activityId="not-an-object-id",
    )
    assert linked.status_code == 422

    client.delete(f"/api/documents/{document['id']}", headers=faculty_headers)
    refreshed = client.get(
        f"/api/activities/{activity['id']}", headers=faculty_headers
    ).get_json()
    assert refreshed["documentId"] is None


def test_admin_and_hod_document_verification_workflow(
    client, faculty_headers, hod_headers, admin_headers
):
    faculty = client.get("/api/auth/me", headers=faculty_headers).get_json()
    document = _upload(client, faculty_headers, title="Verification evidence").get_json()[
        "data"
    ]

    queue = client.get("/api/admin/documents", headers=admin_headers)
    assert queue.status_code == 200
    item = next(entry for entry in queue.get_json() if entry["id"] == document["id"])
    assert item["status"] == "Pending"
    assert item["facultyName"]
    assert item["employeeId"] == faculty["employeeId"]
    assert item["department"]
    assert item["downloadUrl"].endswith("/download")

    filtered = client.get(
        f"/api/admin/documents?status=Pending&facultyId={faculty['id']}",
        headers=admin_headers,
    )
    assert filtered.status_code == 200
    assert [entry["id"] for entry in filtered.get_json()] == [document["id"]]

    searched = client.get(
        "/api/admin/documents?search=Verification", headers=admin_headers
    )
    assert searched.status_code == 200
    assert any(entry["id"] == document["id"] for entry in searched.get_json())

    invalid_filter = client.get(
        "/api/admin/documents?status=Unknown", headers=admin_headers
    )
    assert invalid_filter.status_code == 422

    verified = client.put(
        f"/api/admin/documents/{document['id']}/verify",
        headers=admin_headers,
        json={"status": "Verified", "remarks": "Original certificate checked."},
    )
    assert verified.status_code == 200, verified.get_json()
    payload = verified.get_json()["data"]
    assert payload["status"] == "Verified"
    assert payload["remarks"] == "Original certificate checked."
    assert payload["verifiedByName"]
    assert payload["verifiedAt"]

    metrics = client.get("/api/admin/metrics", headers=admin_headers).get_json()
    assert metrics["totalDocuments"] >= 1
    assert {
        "pendingDocuments",
        "verifiedDocuments",
        "rejectedDocuments",
    } <= set(metrics)

    # The HOD queue is scoped to the department and can also verify evidence.
    hod_queue = client.get("/api/hod/documents", headers=hod_headers)
    assert hod_queue.status_code == 200
    assert any(entry["id"] == document["id"] for entry in hod_queue.get_json())

    rejected_document = _upload(
        client, faculty_headers, title="Rejected evidence"
    ).get_json()["data"]
    missing_remarks = client.put(
        f"/api/hod/documents/{rejected_document['id']}/verify",
        headers=hod_headers,
        json={"status": "Rejected"},
    )
    assert missing_remarks.status_code == 422
    rejected = client.put(
        f"/api/hod/documents/{rejected_document['id']}/verify",
        headers=hod_headers,
        json={"status": "Rejected", "remarks": "The scan is not legible."},
    )
    assert rejected.status_code == 200
    assert rejected.get_json()["data"]["status"] == "Rejected"

    notifications = client.get("/api/notifications", headers=faculty_headers)
    assert notifications.status_code == 200
    titles = {item["title"] for item in notifications.get_json()}
    assert {"Document Verified", "Document Rejected"} <= titles

    # A HOD cannot verify evidence that belongs to another department.
    outside_headers = headers(client, "faculty3@college.edu")
    outside_document = _upload(
        client, outside_headers, title="Other department evidence"
    ).get_json()["data"]
    forbidden = client.put(
        f"/api/hod/documents/{outside_document['id']}/verify",
        headers=hod_headers,
        json={"status": "Verified", "remarks": "Should not be allowed."},
    )
    assert forbidden.status_code == 403
    outside_queue = client.get(
        f"/api/hod/documents?facultyId={outside_document['faculty_id']}",
        headers=hod_headers,
    )
    assert outside_queue.status_code == 403

    # Faculty accounts cannot use the verification queues.
    assert (
        client.get("/api/admin/documents", headers=faculty_headers).status_code == 403
    )
    assert client.get("/api/hod/documents", headers=faculty_headers).status_code == 403


def test_document_access_is_scoped(client, faculty_headers, hod_headers, admin_headers):
    document = _upload(client, faculty_headers).get_json()["data"]

    other = headers(client, "faculty2@college.edu")
    response = client.get(
        f"/api/documents/{document['id']}/download", headers=other
    )
    assert response.status_code == 403
    response = client.delete(f"/api/documents/{document['id']}", headers=other)
    assert response.status_code == 404

    response = client.get(
        f"/api/documents/{document['id']}/download", headers=hod_headers
    )
    assert response.status_code == 200

    response = client.get(
        f"/api/documents/{document['id']}/download", headers=admin_headers
    )
    assert response.status_code == 200

    outside = headers(client, "faculty3@college.edu")
    response = client.get(
        f"/api/documents/{document['id']}/download", headers=outside
    )
    assert response.status_code == 403
