"""Faculty-owned Category I, II and III activity routes."""
from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import jwt_required

from app.db import get_db
from app.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.serializers import activity_dict
from app.services.activity_service import (
    apply_activity_filters,
    build_activity_document,
    normalize_status,
)
from app.utils.activity_log import notify, notify_role, write_audit
from app.utils.auth import current_user, role_required
from app.utils.helpers import now_utc
from app.utils.responses import json_body, success

activities_bp = Blueprint("activities", __name__, url_prefix="/api/activities")

EDITABLE_STATUSES = {"Draft", "Rejected"}


def _owned_activity(activity_id, user):
    try:
        activity = get_db().activities.find_one(
            {"_id": ObjectId(str(activity_id)), "faculty_id": user["_id"]}
        )
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid activity id.") from exc
    if not activity:
        raise NotFoundError("Activity not found.")
    return activity


@activities_bp.get("")
@jwt_required()
@role_required("faculty")
def list_activities():
    user = current_user()
    db = get_db()
    query = apply_activity_filters({"faculty_id": user["_id"]}, request.args)
    activities = list(
        db.activities.find(query).sort(
            [("activity_date", -1), ("created_at", -1), ("_id", -1)]
        )
    )
    return jsonify([activity_dict(item, db) for item in activities])


@activities_bp.get("/<activity_id>")
@jwt_required()
@role_required("faculty")
def get_activity(activity_id):
    user = current_user()
    activity = _owned_activity(activity_id, user)
    return jsonify(activity_dict(activity, get_db()))


@activities_bp.post("")
@jwt_required()
@role_required("faculty")
def create_activity():
    user = current_user()
    data = json_body()
    requested_status = normalize_status(data.get("status"), "Draft")
    if requested_status not in {"Draft", "Pending"}:
        raise ValidationError("A new activity can only be saved as Draft or submitted as Pending.")

    doc = build_activity_document(data, user)
    doc["status"] = requested_status
    now = now_utc()
    doc["created_at"] = now
    doc["updated_at"] = now
    if requested_status == "Pending":
        doc["submitted_at"] = now
    doc["_id"] = get_db().activities.insert_one(doc).inserted_id
    write_audit(
        user,
        "ACTIVITY_CREATED",
        f"{doc.get('title')} ({doc.get('category_code')})",
        {"status": requested_status},
    )
    if requested_status == "Pending":
        notify_role(
            "hod",
            user.get("department_id"),
            "New activity submitted",
            f"{user.get('name')} submitted '{doc.get('title')}' for verification.",
            "submission",
        )
    return success(activity_dict(doc, get_db()), "Activity created successfully.", 201)


@activities_bp.put("/<activity_id>")
@jwt_required()
@role_required("faculty")
def update_activity(activity_id):
    user = current_user()
    activity = _owned_activity(activity_id, user)
    if activity.get("status") not in EDITABLE_STATUSES:
        raise ConflictError("A pending or approved activity can no longer be edited.")
    data = json_body()
    doc = build_activity_document(data, user, existing=activity)
    doc["status"] = activity.get("status", "Draft")
    doc["updated_at"] = now_utc()
    get_db().activities.update_one({"_id": activity["_id"]}, {"$set": doc})
    updated = get_db().activities.find_one({"_id": activity["_id"]})
    write_audit(user, "ACTIVITY_UPDATED", updated.get("title"))
    return success(activity_dict(updated, get_db()), "Activity updated successfully.")


@activities_bp.delete("/<activity_id>")
@jwt_required()
@role_required("faculty")
def delete_activity(activity_id):
    user = current_user()
    activity = _owned_activity(activity_id, user)
    if activity.get("status") not in EDITABLE_STATUSES:
        raise ConflictError("Only draft or rejected activities can be deleted.")
    get_db().activities.delete_one({"_id": activity["_id"]})
    get_db().documents.update_many(
        {"activity_id": activity["_id"]}, {"$set": {"activity_id": None}}
    )
    write_audit(user, "ACTIVITY_DELETED", activity.get("title"))
    return success(message="Activity deleted successfully.")


@activities_bp.post("/<activity_id>/submit")
@jwt_required()
@role_required("faculty")
def submit_activity(activity_id):
    user = current_user()
    activity = _owned_activity(activity_id, user)
    status = activity.get("status", "Draft")
    if status not in EDITABLE_STATUSES:
        raise ConflictError("Only draft or rejected activities can be submitted.")
    if current_app.config.get("REQUIRE_ACTIVITY_DOCUMENT_FOR_SUBMISSION") and not activity.get(
        "document_id"
    ):
        raise ValidationError("Attach supporting evidence before submitting this activity.")

    now = now_utc()
    get_db().activities.update_one(
        {"_id": activity["_id"]},
        {"$set": {"status": "Pending", "submitted_at": now, "updated_at": now}},
    )
    updated = get_db().activities.find_one({"_id": activity["_id"]})
    notify_role(
        "hod",
        user.get("department_id"),
        "New activity submitted",
        f"{user.get('name')} submitted '{updated.get('title')}' for verification.",
        "submission",
    )
    write_audit(user, "ACTIVITY_SUBMITTED", updated.get("title"))
    return success(activity_dict(updated, get_db()), "Activity submitted for verification.")
