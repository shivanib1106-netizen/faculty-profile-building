from __future__ import annotations

from tests.conftest import headers


def test_profile_returns_contract_shape(client, faculty_headers):
    response = client.get("/api/faculty/profile", headers=faculty_headers)
    assert response.status_code == 200
    payload = response.get_json()
    personal = payload["personalInfo"]
    assert personal["email"] == "faculty@college.edu"
    assert personal["employeeId"] == "FAC101"
    assert personal["department"] == "Computer Science and Engineering"
    assert isinstance(payload["qualifications"], list)
    assert isinstance(payload["work_experiences"], list)
    assert payload["experience_summary"]["total_experience_years"] >= 0


def test_update_personal_profile(client, faculty_headers):
    response = client.put(
        "/api/faculty/profile/personal",
        headers=faculty_headers,
        json={
            "fullName": "Dr. Ramesh Sharma",
            "dateOfBirth": "1980-04-12",
            "gender": "Male",
            "phone": "+91 98765 43210",
            "address": "12 Faculty Quarters, Pune",
            "researchInterests": "Computer vision, medical imaging",
            "designation": "Associate Professor",
        },
    )
    assert response.status_code == 200, response.get_json()
    updated = response.get_json()["data"]
    assert updated["dateOfBirth"] == "1980-04-12"
    assert updated["gender"] == "Male"
    assert updated["phone"] == "+91 98765 43210"
    assert updated["researchInterests"] == "Computer vision, medical imaging"

    response = client.get("/api/faculty/profile", headers=faculty_headers)
    profile = response.get_json()
    assert profile["personalInfo"]["address"] == "12 Faculty Quarters, Pune"


def test_update_profile_rejects_invalid_date_and_duplicate_email(client, faculty_headers):
    response = client.put(
        "/api/faculty/profile/personal",
        headers=faculty_headers,
        json={"dateOfBirth": "not-a-date"},
    )
    assert response.status_code == 422

    response = client.put(
        "/api/faculty/profile/personal",
        headers=faculty_headers,
        json={"email": "faculty2@college.edu"},
    )
    assert response.status_code == 409


def test_qualification_crud(client, faculty_headers):
    created = client.post(
        "/api/faculty/qualifications",
        headers=faculty_headers,
        json={
            "degree": "Ph.D.",
            "specialization": "Computer Science",
            "institution": "IIT Bombay",
            "yearOfPassing": "2009",
            "percentageOrCgpa": "8.7 CGPA",
        },
    )
    assert created.status_code == 201, created.get_json()
    record = created.get_json()["data"]
    assert record["degree"] == "Ph.D."
    assert record["year_of_passing"] == 2009
    qualification_id = record["id"]

    listed = client.get("/api/faculty/qualifications", headers=faculty_headers)
    assert listed.status_code == 200
    assert any(item["id"] == qualification_id for item in listed.get_json())

    updated = client.put(
        f"/api/faculty/qualifications/{qualification_id}",
        headers=faculty_headers,
        json={
            "degree": "Ph.D.",
            "specialization": "Artificial Intelligence",
            "institution": "IIT Bombay",
            "yearOfPassing": "2010",
        },
    )
    assert updated.status_code == 200
    assert updated.get_json()["data"]["specialization"] == "Artificial Intelligence"
    assert updated.get_json()["data"]["yearOfPassing"] == "2010"

    deleted = client.delete(
        f"/api/faculty/qualifications/{qualification_id}", headers=faculty_headers
    )
    assert deleted.status_code == 200

    missing = client.put(
        f"/api/faculty/qualifications/{qualification_id}",
        headers=faculty_headers,
        json={"degree": "M.Tech"},
    )
    assert missing.status_code == 404


def test_qualification_validation_and_ownership(client, faculty_headers):
    response = client.post(
        "/api/faculty/qualifications", headers=faculty_headers, json={"degree": ""}
    )
    assert response.status_code == 422

    response = client.post(
        "/api/faculty/qualifications",
        headers=faculty_headers,
        json={"degree": "M.Tech", "yearOfPassing": "12"},
    )
    assert response.status_code == 422

    created = client.post(
        "/api/faculty/qualifications",
        headers=faculty_headers,
        json={"degree": "M.Tech", "institution": "SPPU", "yearOfPassing": "2005"},
    )
    qualification_id = created.get_json()["data"]["id"]

    other_headers = headers(client, "faculty2@college.edu")
    response = client.put(
        f"/api/faculty/qualifications/{qualification_id}",
        headers=other_headers,
        json={"degree": "M.Sc"},
    )
    assert response.status_code == 404
    response = client.delete(
        f"/api/faculty/qualifications/{qualification_id}", headers=other_headers
    )
    assert response.status_code == 404

    response = client.put(
        "/api/faculty/qualifications/not-an-id",
        headers=faculty_headers,
        json={"degree": "M.Sc"},
    )
    assert response.status_code == 422


def test_experience_crud_and_validation(client, faculty_headers):
    created = client.post(
        "/api/faculty/experience",
        headers=faculty_headers,
        json={
            "institution": "Sinhgad College of Engineering",
            "designation": "Assistant Professor",
            "employmentType": "Full-Time Regular",
            "startDate": "2015-06-01",
            "endDate": "2020-05-31",
        },
    )
    assert created.status_code == 201, created.get_json()
    record = created.get_json()["data"]
    assert record["institution"] == "Sinhgad College of Engineering"
    assert record["startDate"] == "2015-06-01"
    assert record["endDate"] == "2020-05-31"
    experience_id = record["id"]

    current = client.post(
        "/api/faculty/experience",
        headers=faculty_headers,
        json={
            "institution": "College of Engineering & Technology",
            "designation": "Associate Professor",
            "startDate": "2020-06-01",
            "isCurrent": True,
        },
    )
    assert current.status_code == 201
    assert current.get_json()["data"]["isCurrent"] is True

    listed = client.get("/api/faculty/experience", headers=faculty_headers)
    assert listed.status_code == 200
    assert len(listed.get_json()) >= 2

    updated = client.put(
        f"/api/faculty/experience/{experience_id}",
        headers=faculty_headers,
        json={
            "institution": "Sinhgad College of Engineering",
            "designation": "Senior Assistant Professor",
            "startDate": "2015-06-01",
            "endDate": "2020-05-31",
        },
    )
    assert updated.status_code == 200
    assert updated.get_json()["data"]["designation"] == "Senior Assistant Professor"

    invalid = client.post(
        "/api/faculty/experience",
        headers=faculty_headers,
        json={
            "institution": "Bad Dates Institute",
            "designation": "Lecturer",
            "startDate": "2020-01-01",
            "endDate": "2019-01-01",
        },
    )
    assert invalid.status_code == 422

    deleted = client.delete(
        f"/api/faculty/experience/{experience_id}", headers=faculty_headers
    )
    assert deleted.status_code == 200


def test_dashboard_summary(client, faculty_headers):
    response = client.get("/api/faculty/dashboard/summary", headers=faculty_headers)
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["profile"]["employeeId"] == "FAC101"
    assert isinstance(payload["completionPercentage"], int)
    stats = payload["stats"]
    for key in ["totalSubmitted", "totalActivities", "approved", "pending", "rejected", "draft"]:
        assert key in stats
    assert stats["totalActivities"] == len(payload["recentActivities"]) + max(
        0, stats["totalActivities"] - 5
    )
    assert payload["apiScore"]["overallScore"]["finalAccepted"] >= 0
    assert len(payload["apiScore"]["categories"]) == 3
