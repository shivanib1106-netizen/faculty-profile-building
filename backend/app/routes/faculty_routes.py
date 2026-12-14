"""Faculty profile, qualification, experience and dashboard routes."""
from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from app.db import get_db
from app.errors import ConflictError, NotFoundError, ValidationError
from app.serializers import activity_dict, experience_dict, profile_dict, qualification_dict
from app.services.activity_service import resolve_year
from app.services.calculation_service import dashboard_score
from app.utils.activity_log import write_audit
from app.utils.auth import current_user, lookup_department, role_required
from app.utils.helpers import (
    clean_str,
    date_to_bson,
    iso_date,
    now_utc,
    parse_date,
    validate_email,
)
from app.utils.responses import json_body, success

faculty_bp = Blueprint("faculty", __name__, url_prefix="/api/faculty")


def _own_profile(user):
    db = get_db()
    profile = db.faculty_profiles.find_one({"user_id": user["_id"]})
    if not profile:
        now = now_utc()
        parts = (user.get("name") or "").split(" ", 1)
        profile = {
            "user_id": user["_id"],
            "employee_id": user.get("employee_id"),
            "first_name": parts[0],
            "last_name": parts[1] if len(parts) > 1 else "",
            "department_id": user.get("department_id"),
            "designation": user.get("designation"),
            "discipline_group": "science",
            "created_at": now,
            "updated_at": now,
        }
        profile["_id"] = db.faculty_profiles.insert_one(profile).inserted_id
    return profile


def _qualifications(user_id):
    return list(
        get_db()
        .qualifications.find({"user_id": user_id})
        .sort([("year_of_passing", -1), ("created_at", -1)])
    )


def _experience(user_id):
    return list(
        get_db()
        .teaching_experience.find({"user_id": user_id})
        .sort([("from_date", -1), ("created_at", -1)])
    )


def _completion_percentage(profile, qualifications, experience, activity_count):
    checks = [
        bool(profile.get("first_name") or profile.get("last_name")),
        bool(profile.get("date_of_birth")),
        bool(profile.get("gender")),
        bool(profile.get("contact_number")),
        bool(profile.get("address")),
        bool(profile.get("date_of_joining")),
        bool(profile.get("research_interests")),
        bool(profile.get("designation")),
        bool(qualifications),
        bool(experience),
        activity_count > 0,
    ]
    return round(sum(1 for item in checks if item) / len(checks) * 100)


@faculty_bp.get("/profile")
@jwt_required()
@role_required("faculty")
def get_profile():
    user = current_user()
    profile = _own_profile(user)
    return jsonify(
        profile_dict(
            profile,
            user,
            department=lookup_department(user.get("department_id")),
            qualifications=_qualifications(user["_id"]),
            experience=_experience(user["_id"]),
        )
    )


@faculty_bp.put("/profile/personal")
@jwt_required()
@role_required("faculty")
def update_personal():
    user = current_user()
    profile = _own_profile(user)
    data = json_body()
    db = get_db()

    first = data.get("firstName")
    last = data.get("lastName")
    full_name = clean_str(
        data.get("fullName") or data.get("full_name"), "Full name", max_length=150
    )
    if not full_name and (first or last):
        full_name = f"{clean_str(first, 'First name', max_length=75)} {clean_str(last, 'Last name', max_length=75)}".strip()
    if full_name:
        parts = full_name.split(" ", 1)
        if not data.get("firstName"):
            data["firstName"] = parts[0]
        if len(parts) > 1 and not data.get("lastName"):
            data["lastName"] = parts[1]

    updates = {}
    mapping = {
        "date_of_birth": ("dateOfBirth", "date_of_birth", True),
        "date_of_joining": ("dateOfJoining", "date_of_joining", True),
        "gender": ("gender", "gender", False),
        "blood_group": ("bloodGroup", "blood_group", False),
        "address": ("address", "address", False),
        "alternate_email": ("alternateEmail", "alternate_email", False),
        "research_interests": ("researchInterests", "research_interests", False),
        "professional_memberships": ("professionalMemberships", "professional_memberships", False),
        "subjects_handled": ("subjectsHandled", "subjects_handled", False),
        "discipline_group": ("disciplineGroup", "discipline_group", False),
        "photograph": ("photograph", "photograph", False),
    }
    for field, (camel, snake, is_date) in mapping.items():
        value = data.get(camel, data.get(snake))
        if value is not None:
            if is_date:
                updates[field] = date_to_bson(parse_date(value, camel or snake))
            else:
                updates[field] = clean_str(value, camel or snake, max_length=2000)

    if data.get("firstName") is not None:
        updates["first_name"] = clean_str(data.get("firstName"), "First name", max_length=75)
    if data.get("lastName") is not None:
        updates["last_name"] = clean_str(data.get("lastName"), "Last name", max_length=75)

    user_updates = {}
    if full_name:
        user_updates["name"] = full_name
    phone = data.get("phone", data.get("contactNumber", data.get("contact_number")))
    if phone is not None:
        phone_value = clean_str(phone, "Phone", max_length=30)
        updates["contact_number"] = phone_value
        user_updates["phone"] = phone_value
    if data.get("email") is not None:
        email = validate_email(data.get("email"))
        conflict = db.users.find_one({"_id": {"$ne": user["_id"]}, "email": email})
        if conflict:
            raise ConflictError("Another account already uses this email address.")
        user_updates["email"] = email
    designation = data.get("designation")
    if designation is not None:
        designation_value = clean_str(designation, "Designation", max_length=120)
        updates["designation"] = designation_value
        user_updates["designation"] = designation_value
    department_id = data.get("departmentId") or data.get("department_id")
    if department_id:
        department = lookup_department(department_id)
        if not department:
            raise ValidationError("Department not found.")
        updates["department_id"] = department["_id"]
        user_updates["department_id"] = department["_id"]

    updates["updated_at"] = now_utc()
    db.faculty_profiles.update_one({"_id": profile["_id"]}, {"$set": updates})
    if user_updates:
        user_updates["updated_at"] = now_utc()
        db.users.update_one({"_id": user["_id"]}, {"$set": user_updates})
        user = db.users.find_one({"_id": user["_id"]})
    profile = db.faculty_profiles.find_one({"_id": profile["_id"]})
    write_audit(user, "PROFILE_UPDATED", user.get("employee_id"))

    payload = profile_dict(
        profile,
        user,
        department=lookup_department(user.get("department_id")),
        qualifications=_qualifications(user["_id"]),
        experience=_experience(user["_id"]),
    )
    return success(payload["personalInfo"], "Profile updated successfully.")


# --------------------------------------------------------------- qualifications
@faculty_bp.get("/qualifications")
@jwt_required()
@role_required("faculty")
def list_qualifications():
    user = current_user()
    return jsonify([qualification_dict(item) for item in _qualifications(user["_id"])])


def _qualification_values(data):
    degree = clean_str(data.get("degree"), "Degree", required=True, max_length=150)
    specialization = clean_str(
        data.get("specialization"), "Specialization", max_length=200
    )
    institution = clean_str(
        data.get("institution") or data.get("university") or data.get("boardUniversity"),
        "Institution / university",
        max_length=200,
    )
    year_raw = clean_str(
        data.get("yearOfPassing", data.get("year_of_passing")),
        "Year of passing",
        max_length=20,
    )
    year = None
    if year_raw:
        digits = "".join(ch for ch in year_raw if ch.isdigit())
        if len(digits) == 4:
            year = int(digits)
        elif digits:
            raise ValidationError("Year of passing must be a 4-digit year.")
    percentage = clean_str(
        data.get("percentageOrCgpa", data.get("percentage_or_cgpa")),
        "Percentage / CGPA",
        max_length=50,
    )
    return {
        "degree": degree,
        "specialization": specialization,
        "institution": institution,
        "board_university": institution,
        "year_of_passing": year,
        "percentage_or_cgpa": percentage,
    }


@faculty_bp.post("/qualifications")
@jwt_required()
@role_required("faculty")
def add_qualification():
    user = current_user()
    db = get_db()
    profile = _own_profile(user)
    now = now_utc()
    doc = {
        **_qualification_values(json_body()),
        "user_id": user["_id"],
        "faculty_profile_id": profile["_id"],
        "created_at": now,
        "updated_at": now,
    }
    doc["_id"] = db.qualifications.insert_one(doc).inserted_id
    write_audit(user, "QUALIFICATION_ADDED", doc.get("degree"))
    return success(qualification_dict(doc), "Qualification added successfully.", 201)


def _owned_qualification(record_id, user):
    try:
        record = get_db().qualifications.find_one(
            {"_id": ObjectId(str(record_id)), "user_id": user["_id"]}
        )
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid qualification id.") from exc
    if not record:
        raise NotFoundError("Qualification not found.")
    return record


@faculty_bp.put("/qualifications/<record_id>")
@jwt_required()
@role_required("faculty")
def update_qualification(record_id):
    user = current_user()
    record = _owned_qualification(record_id, user)
    db = get_db()
    values = _qualification_values(json_body())
    values["updated_at"] = now_utc()
    db.qualifications.update_one({"_id": record["_id"]}, {"$set": values})
    write_audit(user, "QUALIFICATION_UPDATED", values.get("degree"))
    return success(
        qualification_dict(db.qualifications.find_one({"_id": record["_id"]})),
        "Qualification updated successfully.",
    )


@faculty_bp.delete("/qualifications/<record_id>")
@jwt_required()
@role_required("faculty")
def delete_qualification(record_id):
    user = current_user()
    record = _owned_qualification(record_id, user)
    get_db().qualifications.delete_one({"_id": record["_id"]})
    write_audit(user, "QUALIFICATION_DELETED", record.get("degree"))
    return success(message="Qualification deleted successfully.")


# ------------------------------------------------------------------- experience
@faculty_bp.get("/experience")
@jwt_required()
@role_required("faculty")
def list_experience():
    user = current_user()
    return jsonify([experience_dict(item) for item in _experience(user["_id"])])


def _experience_values(data):
    institution = clean_str(
        data.get("institution") or data.get("organization"),
        "Institution / organisation",
        required=True,
        max_length=200,
    )
    designation = clean_str(
        data.get("designation"), "Designation", required=True, max_length=120
    )
    employment_type = clean_str(
        data.get("employmentType", data.get("employment_type")),
        "Employment type",
        max_length=80,
    )
    start = parse_date(
        data.get("startDate", data.get("start_date", data.get("from_date"))),
        "Start date",
        required=True,
    )
    is_current = bool(data.get("isCurrent", data.get("is_current", False)))
    end = None if is_current else parse_date(
        data.get("endDate", data.get("end_date", data.get("to_date"))), "End date"
    )
    if end and end < start:
        raise ValidationError("End date cannot be earlier than the start date.")
    return {
        "organization": institution,
        "designation": designation,
        "employment_type": employment_type or "Full-Time Regular",
        "experience_type": employment_type or "Full-Time Regular",
        "from_date": date_to_bson(start),
        "to_date": date_to_bson(end),
        "is_current": is_current,
        "description": clean_str(
            data.get("totalExperience", data.get("description")),
            "Total experience",
            max_length=500,
        ),
    }


@faculty_bp.post("/experience")
@jwt_required()
@role_required("faculty")
def add_experience():
    user = current_user()
    db = get_db()
    profile = _own_profile(user)
    now = now_utc()
    doc = {
        **_experience_values(json_body()),
        "user_id": user["_id"],
        "faculty_profile_id": profile["_id"],
        "created_at": now,
        "updated_at": now,
    }
    doc["_id"] = db.teaching_experience.insert_one(doc).inserted_id
    write_audit(user, "EXPERIENCE_ADDED", doc.get("organization"))
    return success(experience_dict(doc), "Experience added successfully.", 201)


def _owned_experience(record_id, user):
    try:
        record = get_db().teaching_experience.find_one(
            {"_id": ObjectId(str(record_id)), "user_id": user["_id"]}
        )
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid experience id.") from exc
    if not record:
        raise NotFoundError("Experience record not found.")
    return record


@faculty_bp.put("/experience/<record_id>")
@jwt_required()
@role_required("faculty")
def update_experience(record_id):
    user = current_user()
    record = _owned_experience(record_id, user)
    db = get_db()
    values = _experience_values(json_body())
    values["updated_at"] = now_utc()
    db.teaching_experience.update_one({"_id": record["_id"]}, {"$set": values})
    write_audit(user, "EXPERIENCE_UPDATED", values.get("organization"))
    return success(
        experience_dict(db.teaching_experience.find_one({"_id": record["_id"]})),
        "Experience updated successfully.",
    )


@faculty_bp.delete("/experience/<record_id>")
@jwt_required()
@role_required("faculty")
def delete_experience(record_id):
    user = current_user()
    record = _owned_experience(record_id, user)
    get_db().teaching_experience.delete_one({"_id": record["_id"]})
    write_audit(user, "EXPERIENCE_DELETED", record.get("organization"))
    return success(message="Experience deleted successfully.")


# -------------------------------------------------------------------- dashboard
@faculty_bp.get("/dashboard/summary")
@jwt_required()
@role_required("faculty")
def dashboard_summary():
    user = current_user()
    profile = _own_profile(user)
    db = get_db()
    qualifications = _qualifications(user["_id"])
    experience = _experience(user["_id"])
    year = resolve_year(None, db)

    query = {"faculty_id": user["_id"]}
    if year:
        query["academic_year_id"] = year["_id"]
    activities = list(
        db.activities.find(query).sort([("updated_at", -1), ("created_at", -1)])
    )
    counts = {"Draft": 0, "Pending": 0, "Approved": 0, "Rejected": 0}
    for activity in activities:
        status = activity.get("status", "Draft")
        counts[status] = counts.get(status, 0) + 1

    score = dashboard_score(user["_id"], year["_id"] if year else None, db)
    payload = profile_dict(
        profile,
        user,
        department=lookup_department(user.get("department_id")),
        qualifications=qualifications,
        experience=experience,
    )
    return jsonify(
        {
            "profile": payload["personalInfo"],
            "completionPercentage": _completion_percentage(
                profile, qualifications, experience, len(activities)
            ),
            "stats": {
                "totalSubmitted": counts.get("Pending", 0)
                + counts.get("Approved", 0)
                + counts.get("Rejected", 0),
                "totalActivities": len(activities),
                "approved": counts.get("Approved", 0),
                "pending": counts.get("Pending", 0),
                "rejected": counts.get("Rejected", 0),
                "draft": counts.get("Draft", 0),
            },
            "apiScore": score,
            "recentActivities": [activity_dict(item, db) for item in activities[:5]],
        }
    )
