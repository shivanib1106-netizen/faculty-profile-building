"""HOD department, verification and report routes."""
from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify, request, send_file
from flask_jwt_extended import jwt_required

from app.db import get_db
from app.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.serializers import (
    activity_dict,
    experience_dict,
    profile_dict,
    qualification_dict,
)
from app.services.activity_service import apply_activity_filters, resolve_year
from app.services.calculation_service import dashboard_score, get_settings
from app.services.document_service import (
    apply_document_verification,
    build_document_query,
    document_context,
)
from app.services.reports import build_department_report, render_pdf
from app.utils.activity_log import notify, write_audit
from app.utils.auth import current_user, lookup_department, role_required
from app.utils.helpers import clean_str, now_utc, object_id_str
from app.utils.responses import json_body, success

hod_bp = Blueprint("hod", __name__, url_prefix="/api/hod")

REPORT_TYPES = {"department-summary", "faculty-api", "verification"}


def _department_or_error(user):
    if not user.get("department_id"):
        raise ForbiddenError("Your HOD account is not linked to a department.")
    department = lookup_department(user.get("department_id"))
    if not department:
        raise ForbiddenError("Your department could not be found.")
    return department


def _dept_faculty(department_id):
    return list(
        get_db()
        .users.find({"role": "faculty", "department_id": department_id})
        .sort([("name", 1)])
    )


def _dept_faculty_ids(department_id):
    return [user["_id"] for user in _dept_faculty(department_id)]


def _target_faculty(faculty_id, user):
    db = get_db()
    try:
        faculty = db.users.find_one({"_id": ObjectId(str(faculty_id))})
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid faculty id.") from exc
    if not faculty or faculty.get("role") != "faculty":
        raise NotFoundError("Faculty member not found.")
    if faculty.get("department_id") != user.get("department_id"):
        raise ForbiddenError("This faculty member belongs to another department.")
    return faculty


@hod_bp.get("/summary")
@jwt_required()
@role_required("hod")
def summary():
    user = current_user()
    department = _department_or_error(user)
    db = get_db()
    year = resolve_year(None, db)
    faculty = _dept_faculty(department["_id"])
    faculty_ids = [member["_id"] for member in faculty]
    query = {"faculty_id": {"$in": faculty_ids}}
    if year:
        query["academic_year_id"] = year["_id"]
    activities = list(db.activities.find(query).sort([("created_at", -1)])) if faculty_ids else []

    def count(status):
        return sum(1 for item in activities if item.get("status") == status)

    recent = sorted(
        [item for item in activities if item.get("status") in {"Pending", "Approved", "Rejected"}],
        key=lambda item: item.get("submitted_at") or item.get("created_at") or now_utc(),
        reverse=True,
    )[:6]

    document_counts = {
        "pendingDocuments": 0,
        "verifiedDocuments": 0,
        "rejectedDocuments": 0,
    }
    if faculty_ids:
        for status, key in (
            ("Pending", "pendingDocuments"),
            ("Verified", "verifiedDocuments"),
            ("Rejected", "rejectedDocuments"),
        ):
            document_counts[key] = db.documents.count_documents(
                {"faculty_id": {"$in": faculty_ids}, "verification_status": status}
            )

    overview = []
    for member in faculty:
        member_activities = [item for item in activities if item.get("faculty_id") == member["_id"]]
        score = dashboard_score(member["_id"], year["_id"] if year else None, db)
        overview.append(
            {
                "id": object_id_str(member["_id"]),
                "name": member.get("name") or member.get("username"),
                "employeeId": member.get("employee_id"),
                "submitted": sum(
                    1
                    for item in member_activities
                    if item.get("status") in {"Pending", "Approved", "Rejected"}
                ),
                "approved": sum(1 for item in member_activities if item.get("status") == "Approved"),
                "pending": sum(1 for item in member_activities if item.get("status") == "Pending"),
                "score": (score or {}).get("overallScore", {}).get("finalAccepted"),
                "status": "Active" if member.get("is_active", True) else "Inactive",
            }
        )

    return jsonify(
        {
            "departmentId": object_id_str(department["_id"]),
            "departmentName": department.get("name"),
            "academicYear": (year or {}).get("year_label"),
            "totalFaculty": len(faculty),
            "totalSubmitted": sum(
                1 for item in activities if item.get("status") in {"Pending", "Approved", "Rejected"}
            ),
            "pendingVerification": count("Pending"),
            "approvedActivities": count("Approved"),
            "rejectedActivities": count("Rejected"),
            **document_counts,
            "recentSubmissions": [activity_dict(item, db) for item in recent],
            "facultyScoreOverview": overview,
        }
    )


@hod_bp.get("/faculty")
@jwt_required()
@role_required("hod")
def faculty_list():
    user = current_user()
    department = _department_or_error(user)
    db = get_db()
    year = resolve_year(None, db)
    members = _dept_faculty(department["_id"])
    query = {"faculty_id": {"$in": [member["_id"] for member in members]}}
    if year:
        query["academic_year_id"] = year["_id"]
    activities = list(db.activities.find(query)) if members else []

    payload = []
    for member in members:
        member_activities = [item for item in activities if item.get("faculty_id") == member["_id"]]
        score = dashboard_score(member["_id"], year["_id"] if year else None, db)
        payload.append(
            {
                "id": object_id_str(member["_id"]),
                "name": member.get("name") or member.get("username"),
                "employeeId": member.get("employee_id"),
                "designation": member.get("designation"),
                "email": member.get("email"),
                "phone": member.get("phone"),
                "status": "active" if member.get("is_active", True) else "inactive",
                "totalActivities": len(member_activities),
                "approvedActivities": sum(
                    1 for item in member_activities if item.get("status") == "Approved"
                ),
                "pendingActivities": sum(
                    1 for item in member_activities if item.get("status") == "Pending"
                ),
                "currentScore": (score or {}).get("overallScore", {}).get("finalAccepted"),
                "department": department.get("name"),
            }
        )
    return jsonify(payload)


@hod_bp.get("/faculty/<faculty_id>")
@jwt_required()
@role_required("hod")
def faculty_detail(faculty_id):
    user = current_user()
    department = _department_or_error(user)
    faculty = _target_faculty(faculty_id, user)
    db = get_db()
    profile = db.faculty_profiles.find_one({"user_id": faculty["_id"]}) or {}
    qualifications = list(db.qualifications.find({"user_id": faculty["_id"]}))
    experience = list(db.teaching_experience.find({"user_id": faculty["_id"]}))
    year = resolve_year(None, db)
    query = {"faculty_id": faculty["_id"]}
    if year:
        query["academic_year_id"] = year["_id"]
    activities = list(db.activities.find(query).sort([("created_at", -1)]))
    counts = {"Draft": 0, "Pending": 0, "Approved": 0, "Rejected": 0}
    for activity in activities:
        counts[activity.get("status", "Draft")] = counts.get(activity.get("status", "Draft"), 0) + 1
    score = dashboard_score(faculty["_id"], year["_id"] if year else None, db)

    data = profile_dict(
        profile,
        faculty,
        department=department,
        qualifications=qualifications,
        experience=experience,
    )
    completion_checks = [
        bool(profile.get("date_of_birth")),
        bool(profile.get("contact_number")),
        bool(profile.get("address")),
        bool(profile.get("date_of_joining")),
        bool(profile.get("research_interests")),
        bool(qualifications),
        bool(experience),
        bool(activities),
    ]
    return jsonify(
        {
            "profile": data["personalInfo"],
            "qualifications": [qualification_dict(item) for item in qualifications],
            "experience": [experience_dict(item) for item in experience],
            "stats": {
                "totalActivities": len(activities),
                "approved": counts.get("Approved", 0),
                "pending": counts.get("Pending", 0),
                "rejected": counts.get("Rejected", 0),
                "draft": counts.get("Draft", 0),
                "totalSubmitted": counts.get("Pending", 0)
                + counts.get("Approved", 0)
                + counts.get("Rejected", 0),
            },
            "apiScore": score,
            "completionPercentage": round(
                sum(1 for check in completion_checks if check)
                / len(completion_checks)
                * 100
            ),
            "activities": [activity_dict(item, db) for item in activities],
        }
    )


@hod_bp.get("/faculty/<faculty_id>/scores")
@jwt_required()
@role_required("hod")
def faculty_scores(faculty_id):
    user = current_user()
    _department_or_error(user)
    faculty = _target_faculty(faculty_id, user)
    from app.routes.score_routes import score_for_faculty

    return jsonify(score_for_faculty(faculty, request.args.get("academicYear")))


@hod_bp.get("/documents")
@jwt_required()
@role_required("hod")
def department_documents():
    user = current_user()
    department = _department_or_error(user)
    db = get_db()
    faculty_ids = _dept_faculty_ids(department["_id"])
    query = build_document_query(
        db,
        request.args,
        base={"faculty_id": {"$in": faculty_ids}},
        faculty_scope=faculty_ids,
    )
    documents = list(
        db.documents.find(query).sort([("upload_date", -1), ("_id", -1)]).limit(500)
    )
    return jsonify([document_context(document, db) for document in documents])


@hod_bp.put("/documents/<document_id>/verify")
@jwt_required()
@role_required("hod")
def verify_department_document(document_id):
    user = current_user()
    department = _department_or_error(user)
    db = get_db()
    try:
        document = db.documents.find_one({"_id": ObjectId(str(document_id))})
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid document id.") from exc
    if not document:
        raise NotFoundError("Document not found.")
    owner = db.users.find_one({"_id": document.get("faculty_id")})
    if not owner or owner.get("department_id") != department["_id"]:
        raise ForbiddenError("This document belongs to another department.")
    data = json_body()
    updated = apply_document_verification(
        document, user, data.get("status"), data.get("remarks")
    )
    return success(
        document_context(updated, db),
        f"Document {str(updated.get('verification_status')).lower()} successfully.",
    )


@hod_bp.get("/verifications")
@jwt_required()
@role_required("hod")
def verifications():
    user = current_user()
    department = _department_or_error(user)
    db = get_db()
    faculty_ids = _dept_faculty_ids(department["_id"])
    query = apply_activity_filters({"faculty_id": {"$in": faculty_ids}}, request.args, faculty_ids)
    activities = list(
        db.activities.find(query).sort(
            [("submitted_at", -1), ("created_at", -1), ("_id", -1)]
        )
    )
    return jsonify([activity_dict(item, db) for item in activities])


@hod_bp.post("/activities/<activity_id>/verify")
@jwt_required()
@role_required("hod")
def verify_activity(activity_id):
    user = current_user()
    department = _department_or_error(user)
    data = json_body()
    status = str(data.get("status") or "").strip().title()
    if status not in {"Approved", "Rejected"}:
        raise ValidationError("Status must be Approved or Rejected.")
    remarks = clean_str(data.get("remarks") or data.get("hodRemarks"), "Remarks", max_length=2000)
    if status == "Rejected" and not remarks:
        raise ValidationError("Remarks are mandatory when rejecting an activity.")

    db = get_db()
    try:
        activity = db.activities.find_one({"_id": ObjectId(str(activity_id))})
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid activity id.") from exc
    if not activity:
        raise NotFoundError("Activity not found.")
    owner = db.users.find_one({"_id": activity.get("faculty_id")})
    if not owner or owner.get("department_id") != department["_id"]:
        raise ForbiddenError("This activity belongs to another department.")
    if activity.get("status") not in {"Pending"}:
        raise ConflictError("Only pending activities can be verified.")

    now = now_utc()
    db.activities.update_one(
        {"_id": activity["_id"]},
        {
            "$set": {
                "status": status,
                "hod_remarks": remarks,
                "verified_at": now,
                "verified_by_user_id": user["_id"],
                "verified_by_name": user.get("name"),
                "updated_at": now,
            }
        },
    )
    updated = db.activities.find_one({"_id": activity["_id"]})
    notify(
        owner["_id"],
        f"Activity {status}",
        f"Your activity '{updated.get('title')}' was {status.lower()} by the HOD."
        + (f" Remarks: {remarks}" if remarks else ""),
        "approval" if status == "Approved" else "remarks",
    )
    write_audit(
        user,
        f"ACTIVITY_{status.upper()}",
        f"{updated.get('title')} ({owner.get('employee_id')})",
        {"remarks": remarks},
    )
    return success(
        activity_dict(updated, db),
        f"Activity {status.lower()} successfully.",
    )


def _report_bundle(user, report_type, year_label):
    if report_type not in REPORT_TYPES:
        raise ValidationError(
            "Report type must be one of: " + ", ".join(sorted(REPORT_TYPES)) + "."
        )
    department = _department_or_error(user)
    return build_department_report(department, report_type, year_label)


@hod_bp.get("/reports")
@jwt_required()
@role_required("hod")
def report_preview():
    user = current_user()
    bundle = _report_bundle(
        user, request.args.get("type", "department-summary"), request.args.get("academicYear")
    )
    return jsonify(bundle["preview"])


@hod_bp.get("/reports/download")
@jwt_required()
@role_required("hod")
def report_download():
    user = current_user()
    bundle = _report_bundle(
        user, request.args.get("type", "department-summary"), request.args.get("academicYear")
    )
    buffer = render_pdf(bundle)
    filename = f"{bundle['preview'].get('reportType', 'department')}_{bundle['preview'].get('academicYear', 'year')}.pdf"
    return send_file(
        buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename,
    )
