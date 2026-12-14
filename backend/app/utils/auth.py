"""Authentication helpers and role decorators."""
from __future__ import annotations

from functools import wraps

from bson import ObjectId
from flask import jsonify
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

from app.db import get_db
from app.errors import ForbiddenError
from app.utils.helpers import object_id_str

ROLES = {"faculty", "hod", "admin"}


def current_user(required=True):
    verify_jwt_in_request()
    identity = get_jwt_identity()
    try:
        user = get_db().users.find_one({"_id": ObjectId(str(identity))})
    except Exception:  # noqa: BLE001
        user = None
    if not user or not user.get("is_active", True):
        if required:
            raise ForbiddenError("Your account is not active. Contact an administrator.")
        return None
    return user


def role_required(*roles):
    allowed = {role.lower() for role in roles}

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = current_user()
            if user.get("role") not in allowed:
                raise ForbiddenError("Your role cannot access this resource.")
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def user_public(user, department=None):
    """Canonical user object consumed by the React client."""
    if not user:
        return None
    department_name = department.get("name") if department else None
    return {
        "id": object_id_str(user["_id"]),
        "name": user.get("name") or user.get("username"),
        "username": user.get("username"),
        "employeeId": user.get("employee_id"),
        "employee_id": user.get("employee_id"),
        "email": user.get("email"),
        "role": user.get("role"),
        "departmentId": object_id_str(user.get("department_id")),
        "department_id": object_id_str(user.get("department_id")),
        "department": department_name,
        "designation": user.get("designation"),
        "phone": user.get("phone"),
        "institutionName": user.get("institution_name"),
        "status": "active" if user.get("is_active", True) else "inactive",
        "is_active": bool(user.get("is_active", True)),
    }


def lookup_department(department_id):
    if not department_id:
        return None
    try:
        return get_db().departments.find_one({"_id": ObjectId(str(department_id))})
    except Exception:  # noqa: BLE001
        return None


def json_error(message, status=400):
    return jsonify({"success": False, "message": message}), status
