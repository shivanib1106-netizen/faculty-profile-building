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
