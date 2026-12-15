"""Read-only API score routes plus explicit calculation/history endpoints."""
from __future__ import annotations

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from app.db import get_db
from app.errors import ForbiddenError, NotFoundError, ValidationError
from app.services.activity_service import resolve_year
from app.services.calculation_service import (
    calculate_for_faculty,
    frontend_score_object,
    get_latest_official,
    list_history,
    score_from_persisted,
)
from app.utils.auth import current_user, role_required
from app.utils.helpers import object_id_str, serialize
from app.utils.responses import json_body, success

scores_bp = Blueprint("scores", __name__, url_prefix="/api/scores")


def score_for_faculty(faculty, year_param=None):
    db = get_db()
    year = resolve_year(year_param, db, required=True)
    official = get_latest_official(faculty["_id"], year["_id"], db)
    if official:
        return score_from_persisted(official, year.get("year_label"))
    result = calculate_for_faculty(
        faculty["_id"],
        year["_id"],
        calculation_type="ALL_ACTIVITIES",
        user_id=faculty["_id"],
        save_history=False,
    )
    if not result.get("activities_breakdown"):
        raise NotFoundError("No calculated score found for this academic year.")
    return frontend_score_object(result, year.get("year_label"))


@scores_bp.get("")
@jwt_required()
@role_required("faculty")
def get_score():
    user = current_user()
    return jsonify(score_for_faculty(user, request.args.get("academicYear")))


@scores_bp.get("/category/<category_key>")
@jwt_required()
@role_required("faculty")
def get_category_score(category_key):
    user = current_user()
    score = score_for_faculty(user, request.args.get("academicYear"))
    target = str(category_key or "").lower().strip()
    if target not in {"cat1", "cat2", "cat3"}:
        raise ValidationError("Category key must be cat1, cat2 or cat3.")
    match = next((item for item in score.get("categories", []) if item.get("key") == target), None)
    if not match:
        raise NotFoundError("Category score not found.")
    return jsonify(match)


@scores_bp.post("/calculate")
@jwt_required()
def calculate_score():
    """Persist a calculation. Faculty may refresh their own official record.

    ``VERIFIED_ONLY`` (the default) only awards points to HOD-approved activities
    with verified evidence. ``ALL_ACTIVITIES`` stores a provisional preview.
    """
    user = current_user()
    data = json_body()
    calculation_type = str(
        data.get("calculationType") or data.get("calculation_type") or "VERIFIED_ONLY"
    ).upper()
    if calculation_type not in {"VERIFIED_ONLY", "ALL_ACTIVITIES"}:
        raise ValidationError("calculationType must be VERIFIED_ONLY or ALL_ACTIVITIES.")
    target_id = data.get("facultyId") or data.get("faculty_id")
    if target_id and user.get("role") not in {"hod", "admin"}:
        raise ValidationError("Only HODs and administrators can calculate for another faculty member.")
    faculty = user
    if target_id:
        from bson import ObjectId

        faculty = get_db().users.find_one({"_id": ObjectId(str(target_id))})
        if not faculty:
            raise NotFoundError("Faculty member not found.")
        if user.get("role") == "hod" and faculty.get("department_id") != user.get("department_id"):
            raise ValidationError("Faculty member is outside your department.")

    profile_id = data.get("profileId") or data.get("profile_id")
    if profile_id and user.get("role") != "admin":
        raise ValidationError("Only administrators can calculate with a specific eligibility profile.")
    if profile_id:
        from app.utils.helpers import clean_str

        profile_id = clean_str(profile_id, "Eligibility profile", max_length=80)

    year = resolve_year(
        data.get("academicYear") or data.get("academicYearId"), get_db(), required=True
    )
    result = calculate_for_faculty(
        faculty["_id"],
        year["_id"],
        calculation_type=calculation_type,
        user_id=user["_id"],
        save_history=True,
        profile_id=profile_id,
    )
    score = frontend_score_object(result, year.get("year_label"))
    score["calculationHistoryId"] = result.get("calculation_history_id")
    return success(score, "API score calculated successfully.", 201)


@scores_bp.get("/history")
@jwt_required()
def calculation_history():
    user = current_user()
    faculty_id = user["_id"]
    if user.get("role") in {"hod", "admin"}:
        requested = request.args.get("facultyId")
        if requested:
            from bson import ObjectId

            try:
                faculty_id = ObjectId(str(requested))
            except Exception as exc:  # noqa: BLE001
                raise ValidationError("Invalid faculty id.") from exc
            if user.get("role") == "hod":
                faculty = get_db().users.find_one({"_id": faculty_id})
                if not faculty or faculty.get("department_id") != user.get("department_id"):
                    raise ForbiddenError(
                        "This faculty member belongs to another department."
                    )
    records = list_history(faculty_id, request.args.get("academicYear"))
    payload = []
    for record in records:
        payload.append(
            {
                "id": object_id_str(record["_id"]),
                "academicYear": record.get("academic_year_label"),
                "frameworkId": record.get("framework_id"),
                "ruleVersion": record.get("rule_version"),
                "calculationType": record.get("calculation_type"),
                "status": record.get("status"),
                "totalRawScore": record.get("total_raw_score"),
                "totalEligibleScore": record.get("total_eligible_score"),
                "totalFinalScore": record.get("total_final_score"),
                "researchPaperCount": record.get("research_paper_count"),
                "calculationDate": serialize(record.get("calculation_date")),
            }
        )
    return jsonify(payload)


@scores_bp.get("/history/<calculation_id>")
@jwt_required()
def calculation_detail(calculation_id):
    from bson import ObjectId

    from app.errors import ForbiddenError

    user = current_user()
    try:
        record = get_db().api_calculations.find_one({"_id": ObjectId(calculation_id)})
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid calculation id.") from exc
    if not record:
        raise NotFoundError("Calculation not found.")
    if record.get("faculty_id") != user["_id"] and user.get("role") not in {"hod", "admin"}:
        raise ForbiddenError("You cannot access this calculation.")
    if user.get("role") == "hod":
        faculty = get_db().users.find_one({"_id": record.get("faculty_id")})
        if not faculty or faculty.get("department_id") != user.get("department_id"):
            raise ForbiddenError("This calculation belongs to another department.")
    payload = serialize(record)
    return jsonify(payload)
