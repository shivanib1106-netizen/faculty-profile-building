"""Administrator routes."""
from __future__ import annotations

import re
import secrets

from bson import ObjectId
from flask import Blueprint, jsonify, request, send_file
from flask_jwt_extended import jwt_required
from werkzeug.security import generate_password_hash

from app.db import get_db
from app.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.serializers import (
    audit_dict,
    category_dict,
    department_dict,
    rule_dict,
    year_dict,
)
from app.services.activity_service import resolve_year
from app.services.calculation_service import dashboard_score, get_settings
from app.services.document_service import (
    apply_document_verification,
    build_document_query,
    document_context,
)
from app.services.reports import build_institution_report, render_pdf
from app.services.ugc_rules import FRAMEWORK_ID, RULE_VERSION, seed_ugc_rules
from app.utils.activity_log import write_audit
from app.utils.auth import current_user, lookup_department, role_required, user_public as _user_public
from app.utils.helpers import (
    clean_str,
    date_to_bson,
    now_utc,
    parse_date,
    serialize,
    validate_email,
)
from app.utils.responses import json_body, success

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")

INSTITUTION_REPORT_TYPES = {
    "institution-summary",
    "faculty-api",
    "category-wise",
    "verification",
}


def _user_with_department(user, db=None):
    db = db if db is not None else get_db()
    department = None
    if user.get("department_id"):
        department = db.departments.find_one({"_id": user["department_id"]})
    payload = _user_public(user, department)
    payload["departmentId"] = str(user.get("department_id")) if user.get("department_id") else None
    payload["institutionName"] = user.get("institution_name")
    return payload


def _department_for(value, db=None):
    db = db if db is not None else get_db()
    if value in (None, ""):
        return None
    text = str(value).strip()
    try:
        found = db.departments.find_one({"_id": ObjectId(text)})
        if found:
            return found
    except Exception:  # noqa: BLE001
        pass
    found = db.departments.find_one(
        {
            "$or": [
                {"name": {"$regex": f"^{re.escape(text)}$", "$options": "i"}},
                {"code": {"$regex": f"^{re.escape(text)}$", "$options": "i"}},
            ]
        }
    )
    return found


# ------------------------------------------------------------------- metrics
@admin_bp.get("/metrics")
@jwt_required()
@role_required("admin")
def metrics():
    db = get_db()
    year = resolve_year(None, db)
    logs = list(db.audit_logs.find({}).sort([("timestamp", -1)]).limit(8))
    return jsonify(
        {
            "totalUsers": db.users.count_documents({}),
            "totalFaculty": db.users.count_documents({"role": "faculty"}),
            "totalDepartments": db.departments.count_documents({}),
            "totalActivities": db.activities.count_documents({}),
            "pendingApprovals": db.activities.count_documents({"status": "Pending"}),
            "totalDocuments": db.documents.count_documents({}),
            "pendingDocuments": db.documents.count_documents(
                {"verification_status": "Pending"}
            ),
            "verifiedDocuments": db.documents.count_documents(
                {"verification_status": "Verified"}
            ),
            "rejectedDocuments": db.documents.count_documents(
                {"verification_status": "Rejected"}
            ),
            "activeAcademicYear": (year or {}).get("year_label"),
            "systemActivitySummary": [
                {
                    "id": str(item["_id"]),
                    "action": (item.get("action") or "Action").replace("_", " ").title(),
                    "target": item.get("target") or "System",
                    "time": serialize(item.get("timestamp")),
                }
                for item in logs
            ],
        }
    )


# --------------------------------------------------------------------- users
@admin_bp.get("/users")
@jwt_required()
@role_required("admin")
def list_users():
    db = get_db()
    users = list(db.users.find({}).sort([("role", 1), ("name", 1)]))
    return jsonify([_user_with_department(user, db) for user in users])


def _validate_role(value, default="faculty"):
    role = clean_str(value, "Role", max_length=20).lower() or default
    if role not in {"faculty", "hod", "admin"}:
        raise ValidationError("Role must be faculty, hod or admin.")
    return role


def _unique_user_fields(db, email, employee_id, exclude_id=None):
    query = {"$or": [{"email": email}, {"employee_id": employee_id}]}
    if exclude_id:
        query["_id"] = {"$ne": exclude_id}
    existing = db.users.find_one(query)
    if existing:
        if existing.get("email") == email:
            raise ConflictError("An account with this email already exists.")
        raise ConflictError("An account with this employee ID already exists.")


def _ensure_profile(user, db):
    profile = db.faculty_profiles.find_one({"user_id": user["_id"]})
    name = user.get("name") or user.get("username") or ""
    parts = name.split(" ", 1)
    now = now_utc()
    values = {
        "employee_id": user.get("employee_id"),
        "first_name": parts[0],
        "last_name": parts[1] if len(parts) > 1 else "",
        "department_id": user.get("department_id"),
        "designation": user.get("designation"),
        "updated_at": now,
    }
    if profile:
        db.faculty_profiles.update_one({"_id": profile["_id"]}, {"$set": values})
        return db.faculty_profiles.find_one({"_id": profile["_id"]})
    values.update(
        {
            "user_id": user["_id"],
            "discipline_group": "science",
            "created_at": now,
        }
    )
    values["_id"] = db.faculty_profiles.insert_one(values).inserted_id
    return values


@admin_bp.post("/users")
@jwt_required()
@role_required("admin")
def create_user():
    actor = current_user()
    data = json_body()
    db = get_db()
    name = clean_str(data.get("name"), "Full name", required=True, max_length=150)
    employee_id = clean_str(data.get("employeeId") or data.get("employee_id"), "Employee ID", required=True, max_length=40).upper()
    email = validate_email(data.get("email"))
    role = _validate_role(data.get("role"))
    phone = clean_str(data.get("phone"), "Phone", max_length=30)
    designation = clean_str(data.get("designation"), "Designation", max_length=120)
    department = _department_for(data.get("departmentId") or data.get("department"))
    if role != "admin" and not department:
        raise ValidationError("Select a department for this role.")
    if role == "admin":
        department = None
    _unique_user_fields(db, email, employee_id)

    temporary = None
    password = clean_str(data.get("password"), "Password", max_length=128)
    if password and len(password) < 8:
        raise ValidationError("Password must be at least 8 characters long.")
    if not password:
        temporary = secrets.token_urlsafe(9)
        password = temporary

    now = now_utc()
    doc = {
        "name": name,
        "username": employee_id.lower(),
        "employee_id": employee_id,
        "email": email,
        "phone": phone,
        "role": role,
        "department_id": department["_id"] if department else None,
        "designation": designation,
        "password_hash": generate_password_hash(password),
        "is_active": True,
        "institution_name": get_settings(db).get("institution_name"),
        "created_at": now,
        "updated_at": now,
    }
    doc["_id"] = db.users.insert_one(doc).inserted_id
    if role in {"faculty", "hod"}:
        _ensure_profile(doc, db)
    write_audit(actor, "USER_CREATED", f"{name} ({employee_id})", {"role": role})
    payload = _user_with_department(doc, db)
    if temporary:
        payload["temporaryPassword"] = temporary
    message = "User account created."
    if temporary:
        message = "User account created. A temporary password was generated."
    return success(payload, message, 201)


@admin_bp.put("/users/<user_id>")
@jwt_required()
@role_required("admin")
def update_user(user_id):
    actor = current_user()
    db = get_db()
    try:
        user = db.users.find_one({"_id": ObjectId(str(user_id))})
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid user id.") from exc
    if not user:
        raise NotFoundError("User not found.")
    data = json_body()

    name = clean_str(data.get("name", user.get("name")), "Full name", required=True, max_length=150)
    employee_id = clean_str(
        data.get("employeeId", user.get("employee_id")), "Employee ID", required=True, max_length=40
    ).upper()
    email = validate_email(data.get("email") or user.get("email"))
    role = _validate_role(data.get("role", user.get("role")))
    department = _department_for(data.get("departmentId") or data.get("department") or user.get("department_id"))
    if role != "admin" and not department:
        raise ValidationError("Select a department for this role.")
    if role == "admin":
        department = None
    _unique_user_fields(db, email, employee_id, exclude_id=user["_id"])

    updates = {
        "name": name,
        "username": employee_id.lower(),
        "employee_id": employee_id,
        "email": email,
        "role": role,
        "phone": clean_str(data.get("phone", user.get("phone")), "Phone", max_length=30),
        "designation": clean_str(data.get("designation", user.get("designation")), "Designation", max_length=120),
        "department_id": department["_id"] if department else None,
        "updated_at": now_utc(),
    }
    password = clean_str(data.get("password"), "Password", max_length=128)
    if password:
        if len(password) < 8:
            raise ValidationError("Password must be at least 8 characters long.")
        updates["password_hash"] = generate_password_hash(password)
    db.users.update_one({"_id": user["_id"]}, {"$set": updates})
    user = db.users.find_one({"_id": user["_id"]})
    if role in {"faculty", "hod"}:
        _ensure_profile(user, db)
    elif user.get("role") == "admin":
        db.faculty_profiles.update_one(
            {"user_id": user["_id"]}, {"$set": {"department_id": None, "updated_at": now_utc()}}
        )
    write_audit(actor, "USER_UPDATED", f"{name} ({employee_id})", {"role": role})
    return success(_user_with_department(user, db), "User updated successfully.")


@admin_bp.patch("/users/<user_id>/status")
@jwt_required()
@role_required("admin")
def toggle_user_status(user_id):
    actor = current_user()
    db = get_db()
    try:
        user = db.users.find_one({"_id": ObjectId(str(user_id))})
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid user id.") from exc
    if not user:
        raise NotFoundError("User not found.")
    if user["_id"] == actor["_id"]:
        raise ConflictError("You cannot deactivate your own administrator account.")
    new_status = not user.get("is_active", True)
    db.users.update_one(
        {"_id": user["_id"]}, {"$set": {"is_active": new_status, "updated_at": now_utc()}}
    )
    user = db.users.find_one({"_id": user["_id"]})
    write_audit(
        actor,
        "USER_STATUS_TOGGLED",
        f"{user.get('name')} ({user.get('employee_id')})",
        {"is_active": new_status},
    )
    return success(
        _user_with_department(user, db),
        f"User {'activated' if new_status else 'deactivated'} successfully.",
    )


@admin_bp.get("/faculty")
@jwt_required()
@role_required("admin")
def faculty_management_list():
    db = get_db()
    year = resolve_year(None, db)
    faculty = list(db.users.find({"role": "faculty"}).sort([("name", 1)]))
    payload = []
    for member in faculty:
        department = lookup_department(member.get("department_id"))
        query = {"faculty_id": member["_id"]}
        if year:
            query["academic_year_id"] = year["_id"]
        activities = list(db.activities.find(query))
        score = dashboard_score(member["_id"], year["_id"] if year else None, db)
        payload.append(
            {
                "id": str(member["_id"]),
                "name": member.get("name"),
                "employeeId": member.get("employee_id"),
                "email": member.get("email"),
                "department": (department or {}).get("name"),
                "departmentId": str(member["department_id"]) if member.get("department_id") else None,
                "designation": member.get("designation"),
                "status": "active" if member.get("is_active", True) else "inactive",
                "totalActivities": len(activities),
                "approvedActivities": sum(1 for item in activities if item.get("status") == "Approved"),
                "pendingActivities": sum(1 for item in activities if item.get("status") == "Pending"),
                "currentScore": (score or {}).get("overallScore", {}).get("finalAccepted"),
            }
        )
    return jsonify(payload)


# ----------------------------------------------------------- documents
@admin_bp.get("/documents")
@jwt_required()
@role_required("admin")
def list_documents_for_verification():
    db = get_db()
    query = build_document_query(db, request.args)
    documents = list(
        db.documents.find(query).sort([("upload_date", -1), ("_id", -1)]).limit(500)
    )
    return jsonify([document_context(document, db) for document in documents])


@admin_bp.put("/documents/<document_id>/verify")
@jwt_required()
@role_required("admin")
def verify_document(document_id):
    actor = current_user()
    db = get_db()
    try:
        document = db.documents.find_one({"_id": ObjectId(str(document_id))})
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid document id.") from exc
    if not document:
        raise NotFoundError("Document not found.")
    data = json_body()
    updated = apply_document_verification(
        document, actor, data.get("status"), data.get("remarks")
    )
    return success(
        document_context(updated, db),
        f"Document {str(updated.get('verification_status')).lower()} successfully.",
    )


# --------------------------------------------------------------- departments
@admin_bp.get("/departments")
@jwt_required()
@role_required("admin")
def list_departments():
    db = get_db()
    departments = list(db.departments.find({}).sort([("name", 1)]))
    return jsonify([department_dict(item, db=db) for item in departments])


def _department_values(data):
    code = clean_str(data.get("code"), "Department code", required=True, max_length=20).upper()
    name = clean_str(data.get("name"), "Department name", required=True, max_length=150)
    hod = clean_str(
        data.get("hod", data.get("hodName")), "HOD name", max_length=150
    )
    status = clean_str(data.get("activeStatus", data.get("status")), "Status", max_length=20) or "Active"
    if status not in {"Active", "Inactive"}:
        raise ValidationError("Department status must be Active or Inactive.")
    return {
        "code": code,
        "name": name,
        "hod_name": hod,
        "description": clean_str(data.get("description"), "Description", max_length=1000),
        "active_status": status,
    }


@admin_bp.post("/departments")
@jwt_required()
@role_required("admin")
def create_department():
    actor = current_user()
    db = get_db()
    values = _department_values(json_body())
    existing = db.departments.find_one(
        {"$or": [{"code": values["code"]}, {"name": values["name"]}]}
    )
    if existing:
        raise ConflictError("A department with this code or name already exists.")
    values["created_at"] = now_utc()
    values["updated_at"] = now_utc()
    values["_id"] = db.departments.insert_one(values).inserted_id
    write_audit(actor, "DEPARTMENT_CREATED", f"{values['name']} ({values['code']})")
    return success(department_dict(values, db=db), "Department created successfully.", 201)


@admin_bp.put("/departments/<department_id>")
@jwt_required()
@role_required("admin")
def update_department(department_id):
    actor = current_user()
    db = get_db()
    try:
        department = db.departments.find_one({"_id": ObjectId(str(department_id))})
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid department id.") from exc
    if not department:
        raise NotFoundError("Department not found.")
    values = _department_values(json_body())
    conflict = db.departments.find_one(
        {
            "_id": {"$ne": department["_id"]},
            "$or": [{"code": values["code"]}, {"name": values["name"]}],
        }
    )
    if conflict:
        raise ConflictError("A department with this code or name already exists.")
    values["updated_at"] = now_utc()
    db.departments.update_one({"_id": department["_id"]}, {"$set": values})
    updated = db.departments.find_one({"_id": department["_id"]})
    write_audit(actor, "DEPARTMENT_UPDATED", updated.get("name"))
    return success(department_dict(updated, db=db), "Department updated successfully.")


# ------------------------------------------------------------ academic years
@admin_bp.get("/academic-years")
@jwt_required()
@role_required("admin")
def list_years():
    years = list(get_db().academic_years.find({}).sort([("start_date", -1)]))
    return jsonify([year_dict(item) for item in years])


def _year_values(data):
    label = clean_str(data.get("year", data.get("yearLabel")), "Academic year", required=True, max_length=9)
    match = re.match(r"^(\d{4})-(\d{4})$", label)
    if not match or int(match.group(2)) != int(match.group(1)) + 1:
        raise ValidationError("Academic year must use the YYYY-YYYY format with consecutive years.")
    status = clean_str(data.get("status"), "Status", max_length=20) or "Upcoming"
    status = status.title()
    if status not in {"Active", "Upcoming", "Archived"}:
        raise ValidationError("Status must be Active, Upcoming or Archived.")
    return {
        "year_label": label,
        "start_date": date_to_bson(parse_date(data.get("startDate"), "Start date")),
        "end_date": date_to_bson(parse_date(data.get("endDate"), "End date")),
        "submission_deadline": date_to_bson(
            parse_date(data.get("submissionDeadline"), "Submission deadline")
        ),
        "status": status,
        "is_active": status == "Active",
    }


@admin_bp.post("/academic-years")
@jwt_required()
@role_required("admin")
def create_year():
    actor = current_user()
    db = get_db()
    values = _year_values(json_body())
    if db.academic_years.find_one({"year_label": values["year_label"]}):
        raise ConflictError("This academic year already exists.")
    now = now_utc()
    if values["is_active"]:
        db.academic_years.update_many(
            {"is_active": True}, {"$set": {"is_active": False, "status": "Archived", "updated_at": now}}
        )
    values["created_at"] = now
    values["updated_at"] = now
    values["_id"] = db.academic_years.insert_one(values).inserted_id
    write_audit(actor, "ACADEMIC_YEAR_CREATED", values["year_label"])
    return success(year_dict(values), "Academic year created successfully.", 201)


@admin_bp.patch("/academic-years/<year_id>/set-active")
@jwt_required()
@role_required("admin")
def set_active_year(year_id):
    actor = current_user()
    db = get_db()
    try:
        year = db.academic_years.find_one({"_id": ObjectId(str(year_id))})
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid academic year id.") from exc
    if not year:
        raise NotFoundError("Academic year not found.")
    now = now_utc()
    db.academic_years.update_many(
        {"_id": {"$ne": year["_id"]}},
        {"$set": {"is_active": False, "status": "Archived", "updated_at": now}},
    )
    db.academic_years.update_one(
        {"_id": year["_id"]},
        {"$set": {"is_active": True, "status": "Active", "updated_at": now}},
    )
    write_audit(actor, "ACADEMIC_YEAR_SET_ACTIVE", year.get("year_label"))
    return success(message=f"Academic year {year.get('year_label')} set to active.")


# -------------------------------------------------------------- scoring rules
@admin_bp.get("/scoring-rules")
@jwt_required()
@role_required("admin")
def list_rules():
    db = get_db()
    if not db.frameworks.find_one({"framework_id": FRAMEWORK_ID}):
        seed_ugc_rules(db)
    rules = list(
        db.scoring_rules.find({"framework_id": FRAMEWORK_ID}).sort(
            [("group", 1), ("rule_code", 1)]
        )
    )
    return jsonify([rule_dict(rule) for rule in rules])


@admin_bp.put("/scoring-rules/<rule_id>")
@jwt_required()
@role_required("admin")
def update_rule(rule_id):
    actor = current_user()
    db = get_db()
    try:
        rule = db.scoring_rules.find_one({"_id": ObjectId(str(rule_id))})
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid rule id.") from exc
    if not rule:
        raise NotFoundError("Scoring rule not found.")
    data = json_body()
    updates = {"updated_at": now_utc()}
    if data.get("maxScore") is not None:
        try:
            value = float(data["maxScore"])
        except (TypeError, ValueError) as exc:
            raise ValidationError("Maximum score must be numeric.") from exc
        if value < 0:
            raise ValidationError("Maximum score cannot be negative.")
        updates["max_score_per_activity"] = value
    if data.get("scorePerUnit") is not None:
        updates["score_per_unit"] = clean_str(
            data.get("scorePerUnit"), "Score basis", max_length=300
        )
    if data.get("ruleVersion") is not None:
        updates["rule_version"] = clean_str(
            data.get("ruleVersion"), "Rule version", required=True, max_length=80
        )
    db.scoring_rules.update_one({"_id": rule["_id"]}, {"$set": updates})
    updated = db.scoring_rules.find_one({"_id": rule["_id"]})
    write_audit(actor, "SCORING_RULE_UPDATED", updated.get("rule_code"))
    return success(rule_dict(updated), "Scoring rule updated successfully.")


# -------------------------------------------------------- activity categories
@admin_bp.get("/activity-categories")
@jwt_required()
@role_required("admin")
def list_categories():
    categories = list(get_db().activity_categories.find({}).sort([("category_code", 1)]))
    return jsonify([category_dict(item) for item in categories])


def _category_values(data, existing=None):
    name = clean_str(data.get("name"), "Category name", required=True, max_length=200)
    key = clean_str(data.get("key"), "Category key", max_length=30)
    if existing:
        key = existing.get("category_key") or existing.get("category_code", "").lower()
    elif not key:
        raise ValidationError("A category key is required.")
    activity_types = data.get("activityTypes")
    if not isinstance(activity_types, list) or not activity_types:
        raise ValidationError("At least one activity type is required.")
    activity_types = [clean_str(item, "Activity type", max_length=150) for item in activity_types if str(item).strip()]
    status = clean_str(data.get("status"), "Status", max_length=20) or "Active"
    if status not in {"Active", "Inactive"}:
        raise ValidationError("Category status must be Active or Inactive.")
    return {
        "category_key": key.lower(),
        "category_code": key.upper().replace("CAT", "CATEGORY_") if key.lower().startswith("cat") else key.upper(),
        "name": name,
        "short_name": clean_str(data.get("shortName"), "Short name", max_length=100) or name,
        "status": status,
        "activity_types": activity_types,
    }


@admin_bp.post("/activity-categories")
@jwt_required()
@role_required("admin")
def create_category():
    actor = current_user()
    db = get_db()
    data = json_body()
    key = clean_str(data.get("key"), "Category key", required=True, max_length=30).lower()
    if db.activity_categories.find_one(
        {"$or": [{"category_key": key}, {"category_code": key.upper().replace("CAT", "CATEGORY_")}]}
    ):
        raise ConflictError("A category with this key already exists.")
    values = _category_values({**data, "key": key})
    values["created_at"] = now_utc()
    values["updated_at"] = now_utc()
    values["_id"] = db.activity_categories.insert_one(values).inserted_id
    write_audit(actor, "ACTIVITY_CATEGORY_CREATED", values["name"])
    return success(category_dict(values), "Activity category created successfully.", 201)


@admin_bp.put("/activity-categories/<category_id>")
@jwt_required()
@role_required("admin")
def update_category(category_id):
    actor = current_user()
    db = get_db()
    try:
        category = db.activity_categories.find_one({"_id": ObjectId(str(category_id))})
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid category id.") from exc
    if not category:
        raise NotFoundError("Activity category not found.")
    data = json_body()
    submitted_key = clean_str(data.get("key"), "Category key", max_length=30).lower()
    existing_key = category.get("category_key") or category.get("category_code", "").lower()
    if submitted_key and submitted_key != existing_key.lower():
        raise ValidationError("The category key cannot be changed after creation.")
    values = _category_values(data, existing=category)
    values["updated_at"] = now_utc()
    db.activity_categories.update_one({"_id": category["_id"]}, {"$set": values})
    updated = db.activity_categories.find_one({"_id": category["_id"]})
    write_audit(actor, "ACTIVITY_CATEGORY_UPDATED", updated.get("name"))
    return success(category_dict(updated), "Activity category updated successfully.")


# ---------------------------------------------------------------- audit logs
@admin_bp.get("/audit-logs")
@jwt_required()
@role_required("admin")
def audit_logs():
    logs = list(get_db().audit_logs.find({}).sort([("timestamp", -1)]).limit(500))
    return jsonify([audit_dict(item) for item in logs])


# ------------------------------------------------------------------ settings
def _settings_payload(db=None):
    db = db if db is not None else get_db()
    settings = get_settings(db)
    framework = db.frameworks.find_one({"framework_id": FRAMEWORK_ID}) or {}
    profiles = framework.get("profiles", [])
    active_profile_id = settings.get("active_profile_id") or "institutional-review"
    active_profile = next(
        (item for item in profiles if item.get("profile_id") == active_profile_id), None
    )
    return {
        "institutionName": settings.get("institution_name"),
        "supportEmail": settings.get("support_email"),
        "allowSelfRegistration": bool(settings.get("allow_self_registration", True)),
        "requireHodRemarksOnRejection": bool(
            settings.get("require_hod_remarks_on_rejection", True)
        ),
        "maxUploadSizeMb": int(settings.get("max_upload_size_mb", 10) or 10),
        "allowedFileTypes": list(
            settings.get("allowed_file_types", ["pdf", "jpg", "jpeg", "png"])
        ),
        "scoringRuleVersion": settings.get("scoring_rule_version")
        or framework.get("rule_version")
        or RULE_VERSION,
        "activeFrameworkId": settings.get("active_framework_id", FRAMEWORK_ID),
        "frameworkName": framework.get("name"),
        "activeProfileId": active_profile_id,
        "activeProfileLabel": (active_profile or {}).get("label"),
        "eligibilityProfiles": [
            {
                "id": item.get("profile_id"),
                "label": item.get("label"),
                "cadre": item.get("cadre"),
                "minResearchScore": item.get("min_research_score"),
                "minPublications": item.get("min_publications"),
                "minCategories": item.get("min_categories"),
                "verificationStatus": item.get("verification_status"),
                "sourceReference": item.get("source_reference"),
            }
            for item in profiles
        ],
    }


@admin_bp.get("/settings")
@jwt_required()
@role_required("admin")
def get_admin_settings():
    return jsonify(_settings_payload())


@admin_bp.put("/settings")
@jwt_required()
@role_required("admin")
def update_admin_settings():
    actor = current_user()
    db = get_db()
    data = json_body()
    updates = {}
    if data.get("institutionName") is not None:
        updates["institution_name"] = clean_str(
            data.get("institutionName"), "Institution name", required=True, max_length=200
        )
    if data.get("supportEmail") is not None:
        updates["support_email"] = validate_email(data.get("supportEmail"))
    if data.get("allowSelfRegistration") is not None:
        updates["allow_self_registration"] = bool(data.get("allowSelfRegistration"))
    if data.get("requireHodRemarksOnRejection") is not None:
        updates["require_hod_remarks_on_rejection"] = bool(
            data.get("requireHodRemarksOnRejection")
        )
    if data.get("maxUploadSizeMb") is not None:
        try:
            size = int(data.get("maxUploadSizeMb"))
        except (TypeError, ValueError) as exc:
            raise ValidationError("Maximum upload size must be a whole number of MB.") from exc
        if size <= 0 or size > 200:
            raise ValidationError("Maximum upload size must be between 1 and 200 MB.")
        updates["max_upload_size_mb"] = size
    if data.get("allowedFileTypes") is not None:
        values = data.get("allowedFileTypes")
        if not isinstance(values, list) or not values:
            raise ValidationError("At least one allowed file type is required.")
        updates["allowed_file_types"] = sorted(
            {
                clean_str(item, "File type", max_length=10).lower().lstrip(".")
                for item in values
                if str(item).strip()
            }
        )
    if data.get("activeProfileId") is not None:
        profile_id = clean_str(
            data.get("activeProfileId"),
            "Eligibility profile",
            required=True,
            max_length=80,
        )
        framework = db.frameworks.find_one({"framework_id": FRAMEWORK_ID})
        if not framework:
            framework = seed_ugc_rules(db)
        valid_profiles = {
            item.get("profile_id") for item in (framework or {}).get("profiles", [])
        }
        if profile_id not in valid_profiles:
            raise ValidationError("Select a valid eligibility profile for this framework.")
        updates["active_profile_id"] = profile_id
    updates["updated_at"] = now_utc()
    db.system_settings.update_one(
        {"_id": "global"}, {"$set": updates, "$setOnInsert": {"created_at": now_utc()}}, upsert=True
    )
    write_audit(actor, "SETTINGS_UPDATED", "System settings", updates)
    return success(_settings_payload(db), "Settings saved successfully.")


# ------------------------------------------------------------------- reports
def _institution_bundle(report_type, year_label):
    if report_type not in INSTITUTION_REPORT_TYPES:
        raise ValidationError(
            "Report type must be one of: " + ", ".join(sorted(INSTITUTION_REPORT_TYPES)) + "."
        )
    return build_institution_report(report_type, year_label)


@admin_bp.get("/reports/preview")
@jwt_required()
@role_required("admin")
def institution_report_preview():
    bundle = _institution_bundle(
        request.args.get("type", "institution-summary"), request.args.get("academicYear")
    )
    return jsonify(bundle["preview"])


@admin_bp.get("/reports/download")
@jwt_required()
@role_required("admin")
def institution_report_download():
    bundle = _institution_bundle(
        request.args.get("type", "institution-summary"), request.args.get("academicYear")
    )
    buffer = render_pdf(bundle)
    return send_file(
        buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"{bundle['preview'].get('reportType', 'institution')}_{bundle['preview'].get('academicYear', 'year')}.pdf",
    )
