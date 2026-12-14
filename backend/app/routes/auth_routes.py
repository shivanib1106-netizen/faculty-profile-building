"""Authentication and account routes."""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import (
    create_access_token,
    get_jwt,
    jwt_required,
)
from werkzeug.security import check_password_hash, generate_password_hash

from app.db import get_db
from app.errors import ApiError, ConflictError, ForbiddenError, ValidationError
from app.services.calculation_service import get_settings
from app.utils.activity_log import write_audit
from app.utils.auth import current_user, user_public
from app.utils.helpers import clean_str, now_utc, object_id_str, validate_email
from app.utils.responses import json_body, success

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

PASSWORD_RULE = re.compile(r"^\S{8,128}$")


def _hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _validate_password(password, field="Password"):
    value = clean_str(password, field, required=True, max_length=128)
    minimum = current_app.config.get("PASSWORD_MIN_LENGTH", 8)
    if len(value) < minimum:
        raise ValidationError(f"{field} must be at least {minimum} characters long.")
    return value


def _department_for_registration(value):
    db = get_db()
    text = clean_str(value, "Department", required=True, max_length=150)
    department = db.departments.find_one(
        {
            "$or": [
                {"name": {"$regex": f"^{re.escape(text)}$", "$options": "i"}},
                {"code": {"$regex": f"^{re.escape(text)}$", "$options": "i"}},
            ]
        }
    )
    if not department:
        raise ApiError(
            "Department not found. Select a department configured by the administrator.",
            400,
        )
    return department


def _user_response(user, db=None):
    db = db if db is not None else get_db()
    department = None
    if user.get("department_id"):
        department = db.departments.find_one({"_id": user["department_id"]})
    return user_public(user, department)


def _profile_for_user(user, name):
    db = get_db()
    existing = db.faculty_profiles.find_one({"user_id": user["_id"]})
    if existing:
        return existing
    parts = clean_str(name, "Name", required=True, max_length=150).split(" ", 1)
    now = now_utc()
    profile = {
        "user_id": user["_id"],
        "employee_id": user.get("employee_id"),
        "first_name": parts[0],
        "last_name": parts[1] if len(parts) > 1 else "",
        "department_id": user.get("department_id"),
        "designation": user.get("designation"),
        "discipline_group": "science",
        "contact_number": user.get("phone"),
        "created_at": now,
        "updated_at": now,
    }
    db.faculty_profiles.insert_one(profile)
    return profile


@auth_bp.post("/login")
def login():
    data = json_body()
    identifier = clean_str(data.get("identifier"), "Email or employee ID", required=True, max_length=150)
    password = clean_str(data.get("password"), "Password", required=True, max_length=128)
    db = get_db()
    pattern = {"$regex": f"^{re.escape(identifier)}$", "$options": "i"}
    user = db.users.find_one({"$or": [{"email": pattern}, {"employee_id": pattern}]})
    if not user or not check_password_hash(user.get("password_hash", ""), password):
        raise ApiError("Invalid email/employee ID or password.", 401)
    if not user.get("is_active", True):
        raise ForbiddenError("This account is inactive. Contact an administrator.")
    token = create_access_token(
        identity=str(user["_id"]),
        additional_claims={
            "role": user.get("role"),
            "name": user.get("name"),
            "employee_id": user.get("employee_id"),
        },
    )
    write_audit(user, "USER_LOGIN", user.get("email"))
    return jsonify({"token": token, "user": _user_response(user, db)}), 200


@auth_bp.post("/register")
def register():
    db = get_db()
    settings = get_settings(db)
    if not settings.get("allow_self_registration", True):
        raise ForbiddenError("Self-registration is disabled. Contact an administrator.")

    data = json_body()
    name = clean_str(
        data.get("name") or data.get("fullName"), "Full name", required=True, max_length=150
    )
    employee_id = clean_str(
        data.get("employeeId") or data.get("employee_id"),
        "Employee ID",
        required=True,
        max_length=40,
    ).upper()
    email = validate_email(data.get("email"))
    phone = clean_str(data.get("phone"), "Phone", required=False, max_length=30)
    designation = clean_str(
        data.get("designation"), "Designation", required=True, max_length=120
    )
    password = _validate_password(data.get("password"))
    department = _department_for_registration(data.get("department") or data.get("departmentId"))

    if db.users.find_one({"email": email}):
        raise ConflictError("An account with this email already exists.")
    if db.users.find_one({"employee_id": employee_id}):
        raise ConflictError("An account with this employee ID already exists.")

    now = now_utc()
    doc = {
        "name": name,
        "username": employee_id.lower(),
        "employee_id": employee_id,
        "email": email,
        "phone": phone,
        "role": "faculty",
        "department_id": department["_id"],
        "designation": designation,
        "password_hash": generate_password_hash(password),
        "is_active": True,
        "institution_name": settings.get("institution_name"),
        "created_at": now,
        "updated_at": now,
    }
    result = db.users.insert_one(doc)
    doc["_id"] = result.inserted_id
    _profile_for_user(doc, name)
    write_audit(doc, "USER_REGISTERED", f"{name} ({employee_id})")
    return success(message="Registration submitted successfully.", status=201)


@auth_bp.post("/forgot-password")
def forgot_password():
    data = json_body()
    email = clean_str(data.get("email"), "Email", required=True, max_length=120).lower()
    db = get_db()
    user = db.users.find_one({"email": email})
    message = "If the email exists, reset instructions have been sent."
    if user:
        token = secrets.token_urlsafe(32)
        minutes = current_app.config.get("PASSWORD_RESET_TOKEN_MINUTES", 30)
        expires = now_utc() + timedelta(minutes=minutes)
        db.password_reset_tokens.delete_many({"user_id": user["_id"], "used": False})
        db.password_reset_tokens.insert_one(
            {
                "user_id": user["_id"],
                "token_hash": _hash_token(token),
                "expires_at": expires,
                "used": False,
                "created_at": now_utc(),
            }
        )
        reset_url = (
            f"{current_app.config.get('FRONTEND_URL', 'http://localhost:3000')}"
            f"/reset-password?token={token}"
        )
        current_app.logger.info("Password reset link for %s: %s", email, reset_url)
        write_audit(user, "PASSWORD_RESET_REQUESTED", email)
    return success(message=message)


@auth_bp.post("/reset-password")
def reset_password():
    data = json_body()
    token = clean_str(data.get("token"), "Reset token", required=True, max_length=200)
    new_password = _validate_password(data.get("newPassword") or data.get("password"), "New password")
    db = get_db()
    record = db.password_reset_tokens.find_one({"token_hash": _hash_token(token), "used": False})
    if not record:
        raise ApiError("The reset token is invalid or has already been used.", 400)
    expires = record.get("expires_at")
    if isinstance(expires, datetime):
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires < datetime.now(timezone.utc):
            raise ApiError("The reset token has expired.", 410)
    user = db.users.find_one({"_id": record["user_id"]})
    if not user:
        raise ApiError("The reset token is invalid.", 400)
    db.users.update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "password_hash": generate_password_hash(new_password),
                "updated_at": now_utc(),
            }
        },
    )
    db.password_reset_tokens.update_one(
        {"_id": record["_id"]}, {"$set": {"used": True, "used_at": now_utc()}}
    )
    write_audit(user, "PASSWORD_RESET_COMPLETED", user.get("email"))
    return success(message="Password updated successfully.")


@auth_bp.post("/change-password")
@jwt_required()
def change_password():
    user = current_user()
    data = json_body()
    old_password = clean_str(data.get("oldPassword"), "Current password", required=True)
    new_password = _validate_password(data.get("newPassword"), "New password")
    if not check_password_hash(user.get("password_hash", ""), old_password):
        raise ApiError("The current password is incorrect.", 400)
    if old_password == new_password:
        raise ValidationError("The new password must differ from the current password.")
    get_db().users.update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "password_hash": generate_password_hash(new_password),
                "updated_at": now_utc(),
            }
        },
    )
    write_audit(user, "PASSWORD_CHANGED", user.get("email"))
    return success(message="Password changed successfully.")


@auth_bp.get("/me")
@jwt_required()
def me():
    user = current_user()
    return jsonify(_user_response(user))


@auth_bp.post("/logout")
@jwt_required()
def logout():
    claims = get_jwt()
    get_db().token_blocklist.insert_one(
        {
            "jti": claims.get("jti"),
            "user_id": ObjectId(str(claims.get("sub"))),
            "created_at": now_utc(),
        }
    )
    return success(message="Signed out.")
