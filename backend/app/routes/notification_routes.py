"""Notification feed routes."""
from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, jsonify
from flask_jwt_extended import jwt_required

from app.db import get_db
from app.errors import NotFoundError, ValidationError
from app.utils.activity_log import serialize_notification
from app.utils.auth import current_user
from app.utils.helpers import now_utc
from app.utils.responses import success

notifications_bp = Blueprint("notifications", __name__, url_prefix="/api/notifications")


@notifications_bp.get("")
@jwt_required()
def list_notifications():
    user = current_user()
    notes = list(
        get_db()
        .notifications.find({"user_id": user["_id"]})
        .sort([("created_at", -1)])
        .limit(200)
    )
    payload = []
    for note in notes:
        item = serialize_notification(note)
        timestamp = item.get("timestamp")
        item["timestamp"] = timestamp.replace("+00:00", "Z") if timestamp else None
        payload.append(item)
    return jsonify(payload)


@notifications_bp.patch("/<notification_id>/read")
@jwt_required()
def mark_read(notification_id):
    user = current_user()
    try:
        note = get_db().notifications.find_one(
            {"_id": ObjectId(str(notification_id)), "user_id": user["_id"]}
        )
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid notification id.") from exc
    if not note:
        raise NotFoundError("Notification not found.")
    get_db().notifications.update_one(
        {"_id": note["_id"]}, {"$set": {"is_read": True, "read_at": now_utc()}}
    )
    return success(message="Notification marked as read.")


@notifications_bp.post("/read-all")
@jwt_required()
def mark_all_read():
    user = current_user()
    get_db().notifications.update_many(
        {"user_id": user["_id"], "is_read": False},
        {"$set": {"is_read": True, "read_at": now_utc()}},
    )
    return success(message="All notifications marked as read.")
