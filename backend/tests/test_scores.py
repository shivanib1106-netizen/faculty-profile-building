from __future__ import annotations

from tests.conftest import headers


def _me(client, token_headers):
    response = client.get("/api/auth/me", headers=token_headers)
    assert response.status_code == 200
    return response.get_json()


def test_score_preview_shape(client, faculty_headers, year_label):
    response = client.get("/api/scores", headers=faculty_headers)
    assert response.status_code == 200, response.get_json()
    score = response.get_json()
    assert score["academicYear"] == year_label
    assert score["frameworkId"] == "ugc-2018-ars"
    assert score["verificationStatus"] == "Provisional"
    assert [category["key"] for category in score["categories"]] == [
        "cat1",
        "cat2",
        "cat3",
    ]
    overall = score["overallScore"]
    for key in ["totalClaimed", "totalApproved", "finalAccepted"]:
        assert key in overall
    assert overall["finalAccepted"] >= 0
    assert score["researchPaperCount"] >= 1
    assert score["sourceReference"].startswith("Appendix II")
    breakdown = score["categories"][2]["breakdown"]
    assert breakdown
    assert any(item["rule"] == "UGC2018-1-RP" for item in breakdown)

    category = client.get("/api/scores/category/cat3", headers=faculty_headers)
    assert category.status_code == 200
    assert category.get_json()["key"] == "cat3"

    invalid = client.get("/api/scores/category/cat9", headers=faculty_headers)
    assert invalid.status_code == 422


def test_calculate_official_and_read_persisted(client, faculty_headers, year_label):
    provisional = client.get("/api/scores", headers=faculty_headers).get_json()

    response = client.post(
        "/api/scores/calculate",
        headers=faculty_headers,
        json={"calculationType": "VERIFIED_ONLY", "academicYear": year_label},
    )
    assert response.status_code == 201, response.get_json()
    official = response.get_json()["data"]
    assert official["verificationStatus"] == "Verified"
    assert official["calculationHistoryId"]
    assert official["overallScore"]["finalAccepted"] > 0
    assert (
        official["overallScore"]["finalAccepted"]
        <= provisional["overallScore"]["finalAccepted"]
    )

    persisted = client.get("/api/scores", headers=faculty_headers).get_json()
    assert persisted["verificationStatus"] == "Verified"
    assert persisted["overallScore"]["finalAccepted"] == official["overallScore"][
        "finalAccepted"
    ]

    history = client.get("/api/scores/history", headers=faculty_headers)
    assert history.status_code == 200
    records = history.get_json()
    assert len(records) == 1
    assert records[0]["status"] == "OFFICIAL"
    assert records[0]["calculationType"] == "VERIFIED_ONLY"
    assert records[0]["totalFinalScore"] == official["overallScore"]["finalAccepted"]
    calculation_id = records[0]["id"]

    detail = client.get(
        f"/api/scores/history/{calculation_id}", headers=faculty_headers
    )
    assert detail.status_code == 200
    payload = detail.get_json()
    assert payload["calculation_type"] == "VERIFIED_ONLY"
    assert payload["framework_id"] == "ugc-2018-ars"
    assert payload["activities_breakdown"]


def test_provisional_calculation_is_stored_separately(client, faculty_headers, year_label):
    response = client.post(
        "/api/scores/calculate",
        headers=faculty_headers,
        json={"calculationType": "ALL_ACTIVITIES", "academicYear": year_label},
    )
    assert response.status_code == 201
    provisional = response.get_json()["data"]
    assert provisional["verificationStatus"] == "Provisional"

    history = client.get("/api/scores/history", headers=faculty_headers).get_json()
    statuses = {record["status"] for record in history}
    assert statuses == {"PROVISIONAL"}

    official = client.post(
        "/api/scores/calculate",
        headers=faculty_headers,
        json={"calculationType": "VERIFIED_ONLY", "academicYear": year_label},
    )
    assert official.status_code == 201
    history = client.get("/api/scores/history", headers=faculty_headers).get_json()
    assert {record["status"] for record in history} == {"PROVISIONAL", "OFFICIAL"}
    assert sum(1 for record in history if record["status"] == "OFFICIAL") == 1


def test_calculate_validation_and_target_rules(client, faculty_headers, year_label):
    response = client.post(
        "/api/scores/calculate",
        headers=faculty_headers,
        json={"calculationType": "SOMETHING", "academicYear": year_label},
    )
    assert response.status_code == 422

    response = client.post(
        "/api/scores/calculate",
        headers=faculty_headers,
        json={"calculationType": "VERIFIED_ONLY", "academicYear": "1999-2000"},
    )
    assert response.status_code == 404

    target = _me(client, headers(client, "faculty2@college.edu"))
    response = client.post(
        "/api/scores/calculate",
        headers=faculty_headers,
        json={
            "calculationType": "VERIFIED_ONLY",
            "academicYear": year_label,
            "facultyId": target["id"],
        },
    )
    assert response.status_code == 422


def test_hod_and_admin_can_calculate_for_faculty(
    client, faculty_headers, hod_headers, admin_headers, year_label
):
    faculty = _me(client, faculty_headers)

    response = client.post(
        "/api/scores/calculate",
        headers=hod_headers,
        json={
            "calculationType": "VERIFIED_ONLY",
            "academicYear": year_label,
            "facultyId": faculty["id"],
        },
    )
    assert response.status_code == 201, response.get_json()

    outside = _me(client, headers(client, "faculty3@college.edu"))
    response = client.post(
        "/api/scores/calculate",
        headers=hod_headers,
        json={
            "calculationType": "VERIFIED_ONLY",
            "academicYear": year_label,
            "facultyId": outside["id"],
        },
    )
    assert response.status_code == 422

    response = client.post(
        "/api/scores/calculate",
        headers=admin_headers,
        json={
            "calculationType": "ALL_ACTIVITIES",
            "academicYear": year_label,
            "facultyId": outside["id"],
        },
    )
    assert response.status_code == 201


def test_calculation_history_visibility(client, faculty_headers, hod_headers, year_label):
    response = client.post(
        "/api/scores/calculate",
        headers=faculty_headers,
        json={"calculationType": "VERIFIED_ONLY", "academicYear": year_label},
    )
    calculation_id = response.get_json()["data"]["calculationHistoryId"]

    faculty = _me(client, faculty_headers)
    other = headers(client, "faculty2@college.edu")
    response = client.get(f"/api/scores/history/{calculation_id}", headers=other)
    assert response.status_code == 403

    response = client.get(f"/api/scores/history/{calculation_id}", headers=hod_headers)
    assert response.status_code == 200

    outside_hod = headers(client, "faculty3@college.edu")
    response = client.get(
        f"/api/scores/history/{calculation_id}", headers=outside_hod
    )
    assert response.status_code == 403

    response = client.get(
        f"/api/scores/history?facultyId={faculty['id']}", headers=hod_headers
    )
    assert response.status_code == 200
    assert len(response.get_json()) == 1

    response = client.get("/api/scores/history/not-an-id", headers=faculty_headers)
    assert response.status_code == 422


def test_hod_score_history_is_department_scoped(client, hod_headers, admin_headers):
    outside = _me(client, headers(client, "faculty3@college.edu"))

    response = client.get(
        f"/api/scores/history?facultyId={outside['id']}", headers=hod_headers
    )
    assert response.status_code == 403

    response = client.get(
        f"/api/scores/history?facultyId={outside['id']}", headers=admin_headers
    )
    assert response.status_code == 200

    response = client.get("/api/scores/history?facultyId=not-an-id", headers=hod_headers)
    assert response.status_code == 422


def test_admin_can_choose_eligibility_profile_for_calculation(
    client, faculty_headers, admin_headers, year_label
):
    faculty = _me(client, faculty_headers)
    response = client.post(
        "/api/scores/calculate",
        headers=faculty_headers,
        json={
            "calculationType": "VERIFIED_ONLY",
            "academicYear": year_label,
            "profileId": "cas-professor",
        },
    )
    assert response.status_code == 422

    response = client.post(
        "/api/scores/calculate",
        headers=admin_headers,
        json={
            "calculationType": "VERIFIED_ONLY",
            "academicYear": year_label,
            "facultyId": faculty["id"],
            "profileId": "cas-professor",
        },
    )
    assert response.status_code == 201, response.get_json()
    payload = response.get_json()["data"]
    assert payload["profileId"] == "cas-professor"
    assert payload["eligibility"]["profile_id"] == "cas-professor"


def test_faculty_report_preview_and_pdf(client, faculty_headers):
    response = client.get(
        "/api/reports/preview?type=faculty-api", headers=faculty_headers
    )
    assert response.status_code == 200
    preview = response.get_json()
    assert preview
    assert any(
        key in preview for key in ("reportType", "facultyName", "academicYear")
    )

    response = client.get(
        "/api/reports/download?type=faculty-api", headers=faculty_headers
    )
    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    assert response.data.startswith(b"%PDF")
    assert "attachment" in response.headers.get("Content-Disposition", "")

    response = client.get("/api/reports/preview?type=nope", headers=faculty_headers)
    assert response.status_code == 422
