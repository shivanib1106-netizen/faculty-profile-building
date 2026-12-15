from __future__ import annotations

from tests.conftest import headers


def _me(client, token_headers):
    return client.get("/api/auth/me", headers=token_headers).get_json()


def test_hod_summary_faculty_and_reports(client, hod_headers, year_label):
    summary = client.get("/api/hod/summary", headers=hod_headers)
    assert summary.status_code == 200
    payload = summary.get_json()
    assert payload["departmentName"] == "Computer Science and Engineering"
    assert payload["academicYear"] == year_label
    assert payload["totalFaculty"] == 2
    assert payload["totalSubmitted"] >= payload["pendingVerification"]
    assert payload["facultyScoreOverview"]

    faculty = client.get("/api/hod/faculty", headers=hod_headers)
    assert faculty.status_code == 200
    members = faculty.get_json()
    emails = {member["email"] for member in members}
    assert emails == {"faculty@college.edu", "faculty2@college.edu"}
    assert all("phone" in member and "currentScore" in member for member in members)
    assert all("password" not in str(member) for member in members)

    target = next(member for member in members if member["email"] == "faculty@college.edu")
    detail = client.get(f"/api/hod/faculty/{target['id']}", headers=hod_headers)
    assert detail.status_code == 200
    data = detail.get_json()
    assert data["profile"]["email"] == "faculty@college.edu"
    assert data["apiScore"]["categories"]
    assert data["stats"]["totalActivities"] >= 1
    assert data["activities"]

    scores = client.get(
        f"/api/hod/faculty/{target['id']}/scores", headers=hod_headers
    )
    assert scores.status_code == 200
    assert scores.get_json()["overallScore"]["finalAccepted"] >= 0

    preview = client.get(
        "/api/hod/reports?type=department-summary", headers=hod_headers
    )
    assert preview.status_code == 200
    assert preview.get_json()["reportType"] == "department-summary"

    download = client.get(
        "/api/hod/reports/download?type=department-summary", headers=hod_headers
    )
    assert download.status_code == 200
    assert download.mimetype == "application/pdf"
    assert download.data.startswith(b"%PDF")

    invalid = client.get("/api/hod/reports?type=unknown", headers=hod_headers)
    assert invalid.status_code == 422


def test_hod_cannot_access_another_department(client, hod_headers):
    ece = _me(client, headers(client, "faculty3@college.edu"))
    response = client.get(f"/api/hod/faculty/{ece['id']}", headers=hod_headers)
    assert response.status_code == 403
    response = client.get(f"/api/hod/faculty/{ece['id']}/scores", headers=hod_headers)
    assert response.status_code == 403
    response = client.get("/api/hod/faculty/not-an-id", headers=hod_headers)
    assert response.status_code == 422


def test_admin_metrics_users_and_lifecycle(client, admin_headers):
    metrics = client.get("/api/admin/metrics", headers=admin_headers)
    assert metrics.status_code == 200
    payload = metrics.get_json()
    assert payload["totalUsers"] >= 5
    assert payload["totalFaculty"] == 3
    assert payload["totalDepartments"] >= 3
    assert payload["totalActivities"] >= 1
    assert "activeAcademicYear" in payload
    assert isinstance(payload["systemActivitySummary"], list)

    users = client.get("/api/admin/users", headers=admin_headers)
    assert users.status_code == 200
    for user in users.get_json():
        assert "password" not in user
        assert "password_hash" not in user
        assert "id" in user and "role" in user

    created = client.post(
        "/api/admin/users",
        headers=admin_headers,
        json={
            "name": "New Lecturer",
            "employeeId": "FAC501",
            "email": "new.lecturer@college.edu",
            "role": "faculty",
            "department": "CSE",
            "designation": "Assistant Professor",
            "password": "StrongPass123",
        },
    )
    assert created.status_code == 201, created.get_json()
    new_user = created.get_json()["data"]
    assert new_user["employeeId"] == "FAC501"
    assert new_user["department"] == "Computer Science and Engineering"

    duplicate = client.post(
        "/api/admin/users",
        headers=admin_headers,
        json={
            "name": "Duplicate",
            "employeeId": "FAC501",
            "email": "other@college.edu",
            "role": "faculty",
            "department": "CSE",
            "password": "StrongPass123",
        },
    )
    assert duplicate.status_code == 409

    invalid = client.post(
        "/api/admin/users",
        headers=admin_headers,
        json={
            "name": "Invalid Role",
            "employeeId": "FAC502",
            "email": "invalid.role@college.edu",
            "role": "principal",
            "department": "CSE",
            "password": "StrongPass123",
        },
    )
    assert invalid.status_code == 422

    updated = client.put(
        f"/api/admin/users/{new_user['id']}",
        headers=admin_headers,
        json={
            "name": "New Lecturer Updated",
            "employeeId": "FAC501",
            "email": "new.lecturer@college.edu",
            "role": "faculty",
            "department": "CSE",
            "designation": "Senior Assistant Professor",
        },
    )
    assert updated.status_code == 200
    assert updated.get_json()["data"]["name"] == "New Lecturer Updated"

    deactivated = client.patch(
        f"/api/admin/users/{new_user['id']}/status", headers=admin_headers, json={}
    )
    assert deactivated.status_code == 200
    assert deactivated.get_json()["data"]["status"] == "inactive"
    login = client.post(
        "/api/auth/login",
        json={"identifier": "new.lecturer@college.edu", "password": "StrongPass123"},
    )
    assert login.status_code == 403

    reactivated = client.patch(
        f"/api/admin/users/{new_user['id']}/status", headers=admin_headers, json={}
    )
    assert reactivated.status_code == 200
    assert reactivated.get_json()["data"]["status"] == "active"

    admin = _me(client, admin_headers)
    self_deactivate = client.patch(
        f"/api/admin/users/{admin['id']}/status", headers=admin_headers, json={}
    )
    assert self_deactivate.status_code == 409


def test_admin_temporary_password_flow(client, admin_headers):
    response = client.post(
        "/api/admin/users",
        headers=admin_headers,
        json={
            "name": "Temp Password User",
            "employeeId": "FAC503",
            "email": "temp.user@college.edu",
            "role": "faculty",
            "department": "ECE",
        },
    )
    assert response.status_code == 201, response.get_json()
    temporary = response.get_json()["data"]["temporaryPassword"]
    assert temporary
    login = client.post(
        "/api/auth/login",
        json={"identifier": "temp.user@college.edu", "password": temporary},
    )
    assert login.status_code == 200


def test_admin_reference_data_management(client, admin_headers):
    departments = client.get("/api/admin/departments", headers=admin_headers)
    assert departments.status_code == 200
    assert len(departments.get_json()) >= 3

    created = client.post(
        "/api/admin/departments",
        headers=admin_headers,
        json={
            "code": "IT",
            "name": "Information Technology",
            "hod": "Dr. IT Head",
            "activeStatus": "Active",
        },
    )
    assert created.status_code == 201, created.get_json()
    department = created.get_json()["data"]
    assert department["code"] == "IT"

    duplicate = client.post(
        "/api/admin/departments",
        headers=admin_headers,
        json={"code": "IT", "name": "Another Name", "activeStatus": "Active"},
    )
    assert duplicate.status_code == 409

    updated = client.put(
        f"/api/admin/departments/{department['id']}",
        headers=admin_headers,
        json={
            "code": "IT",
            "name": "Information Technology",
            "description": "Updated description",
            "activeStatus": "Inactive",
        },
    )
    assert updated.status_code == 200
    assert updated.get_json()["data"]["status"] == "Inactive"

    years = client.get("/api/admin/academic-years", headers=admin_headers)
    assert years.status_code == 200
    assert years.get_json()

    created_year = client.post(
        "/api/admin/academic-years",
        headers=admin_headers,
        json={
            "year": "2030-2031",
            "startDate": "2030-06-01",
            "endDate": "2031-05-31",
            "submissionDeadline": "2031-06-30",
            "status": "Upcoming",
        },
    )
    assert created_year.status_code == 201, created_year.get_json()
    year = created_year.get_json()["data"]
    assert year["year"] == "2030-2031"
    assert year["is_active"] is False

    invalid_year = client.post(
        "/api/admin/academic-years",
        headers=admin_headers,
        json={
            "year": "2030-2032",
            "startDate": "2030-06-01",
            "endDate": "2032-05-31",
            "submissionDeadline": "2032-06-30",
        },
    )
    assert invalid_year.status_code == 422

    activated = client.patch(
        f"/api/admin/academic-years/{year['id']}/set-active",
        headers=admin_headers,
        json={},
    )
    assert activated.status_code == 200
    years = client.get("/api/admin/academic-years", headers=admin_headers).get_json()
    active = [item for item in years if item["is_active"]]
    assert len(active) == 1
    assert active[0]["year"] == "2030-2031"


def test_admin_scoring_rules_and_categories(client, admin_headers):
    rules = client.get("/api/admin/scoring-rules", headers=admin_headers)
    assert rules.status_code == 200
    catalogue = rules.get_json()
    assert len(catalogue) >= 30
    assert all(rule["verificationStatus"] == "verified" for rule in catalogue)
    assert all(rule["sourceReference"] for rule in catalogue)

    rule = catalogue[0]
    updated = client.put(
        f"/api/admin/scoring-rules/{rule['id']}",
        headers=admin_headers,
        json={"maxScore": 5, "ruleVersion": "UGC-2018-ARS-v1.1-test"},
    )
    assert updated.status_code == 200
    assert updated.get_json()["data"]["maxScore"] == 5
    assert updated.get_json()["data"]["ruleVersion"] == "UGC-2018-ARS-v1.1-test"

    invalid = client.put(
        f"/api/admin/scoring-rules/{rule['id']}",
        headers=admin_headers,
        json={"maxScore": -1},
    )
    assert invalid.status_code == 422

    categories = client.get("/api/admin/activity-categories", headers=admin_headers)
    assert categories.status_code == 200
    assert len(categories.get_json()) == 3

    created = client.post(
        "/api/admin/activity-categories",
        headers=admin_headers,
        json={
            "key": "cat4",
            "name": "Category IV - Extension",
            "shortName": "Category IV",
            "activityTypes": ["Extension Activity"],
            "status": "Active",
        },
    )
    assert created.status_code == 201, created.get_json()
    category = created.get_json()["data"]
    assert category["key"] == "cat4"

    duplicate = client.post(
        "/api/admin/activity-categories",
        headers=admin_headers,
        json={"key": "cat4", "name": "Duplicate", "activityTypes": ["X"]},
    )
    assert duplicate.status_code == 409

    updated_category = client.put(
        f"/api/admin/activity-categories/{category['id']}",
        headers=admin_headers,
        json={
            "name": "Category IV - Extension and Outreach",
            "activityTypes": ["Extension Activity", "Outreach"],
            "status": "Active",
        },
    )
    assert updated_category.status_code == 200
    assert updated_category.get_json()["data"]["activityTypes"] == [
        "Extension Activity",
        "Outreach",
    ]


def test_admin_settings_audit_faculty_and_reports(client, admin_headers):
    settings = client.get("/api/admin/settings", headers=admin_headers)
    assert settings.status_code == 200
    original = settings.get_json()
    assert original["activeFrameworkId"] == "ugc-2018-ars"
    assert original["frameworkName"] == "UGC 2018 Academic/Research Score"
    assert original["activeProfileId"] == "institutional-review"
    assert any(
        profile["id"] == "cas-professor"
        for profile in original["eligibilityProfiles"]
    )

    updated = client.put(
        "/api/admin/settings",
        headers=admin_headers,
        json={
            "institutionName": "Updated College",
            "supportEmail": "help@college.edu",
            "allowSelfRegistration": False,
            "maxUploadSizeMb": 20,
            "allowedFileTypes": ["pdf", "png"],
        },
    )
    assert updated.status_code == 200
    assert updated.get_json()["data"]["institutionName"] == "Updated College"
    assert updated.get_json()["data"]["maxUploadSizeMb"] == 20

    invalid = client.put(
        "/api/admin/settings",
        headers=admin_headers,
        json={"maxUploadSizeMb": 1000},
    )
    assert invalid.status_code == 422

    profile_update = client.put(
        "/api/admin/settings",
        headers=admin_headers,
        json={"activeProfileId": "cas-professor"},
    )
    assert profile_update.status_code == 200
    assert profile_update.get_json()["data"]["activeProfileId"] == "cas-professor"
    assert profile_update.get_json()["data"]["activeProfileLabel"].startswith(
        "CAS promotion"
    )

    invalid_profile = client.put(
        "/api/admin/settings",
        headers=admin_headers,
        json={"activeProfileId": "not-a-profile"},
    )
    assert invalid_profile.status_code == 422

    audit = client.get("/api/admin/audit-logs", headers=admin_headers)
    assert audit.status_code == 200
    assert audit.get_json()
    assert all("actor" in item and "action" in item for item in audit.get_json())

    faculty = client.get("/api/admin/faculty", headers=admin_headers)
    assert faculty.status_code == 200
    records = faculty.get_json()
    assert {record["employeeId"] for record in records} >= {"FAC101", "FAC102", "FAC103"}
    assert all("currentScore" in record for record in records)

    preview = client.get(
        "/api/admin/reports/preview?type=institution-summary", headers=admin_headers
    )
    assert preview.status_code == 200
    assert preview.get_json()["reportType"] == "institution-summary"

    download = client.get(
        "/api/admin/reports/download?type=institution-summary", headers=admin_headers
    )
    assert download.status_code == 200
    assert download.mimetype == "application/pdf"
    assert download.data.startswith(b"%PDF")

    invalid_report = client.get(
        "/api/admin/reports/preview?type=unknown", headers=admin_headers
    )
    assert invalid_report.status_code == 422
