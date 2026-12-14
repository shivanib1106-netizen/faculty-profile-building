"""Audit trail and notification helpers."""
from __future__ import annotations

from bson import ObjectId
from flask import request

from app.db import get_db
from app.utils.helpers import now_utc, object_id_str


def write_audit(actor, action, target, meta=None):
    try:
        get_db().audit_logs.insert_one(
            {
                "actor_id": actor.get("_id") if actor else None,
                "actor_name": (actor or {}).get("name") or "System",
                "action": action,
                "target": target,
                "ip_address": request.remote_addr if request else None,
                "timestamp": now_utc(),
                "meta": meta or {},
            }
        )
    except Exception:  # noqa: BLE001
        # Audit logging must never break a business action.
        pass


def notify(user_id, title, message, notification_type="system", link=None):
    if not user_id:
        return None
    try:
        result = get_db().notifications.insert_one(
            {
                "user_id": ObjectId(str(user_id)),
                "title": title,
                "message": message,
                "type": notification_type,
                "link": link,
                "is_read": False,
                "created_at": now_utc(),
            }
        )
        return result.inserted_id
    except Exception:  # noqa: BLE001
        return None


def notify_role(role, department_id, title, message, notification_type="system"):
    query = {"role": role, "is_active": True}
    if department_id:
        query["department_id"] = ObjectId(str(department_id))
    for user in get_db().users.find(query, {"_id": 1}):
        notify(user["_id"], title, message, notification_type)


def serialize_notification(doc):
    return {
        "id": object_id_str(doc["_id"]),
        "title": doc.get("title"),
        "message": doc.get("message"),
        "type": doc.get("type", "system"),
        "read": bool(doc.get("is_read")),
        "is_read": bool(doc.get("is_read")),
        "link": doc.get("link"),
        "timestamp": doc.get("created_at").isoformat() + "Z" if doc.get("created_at") else None,
        "created_at": doc.get("created_at").isoformat() + "Z" if doc.get("created_at") else None,
    }
