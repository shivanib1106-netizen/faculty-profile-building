"""Supporting evidence document routes."""
from __future__ import annotations

from bson import ObjectId
from flask import Blueprint, current_app, jsonify, request, send_file
from flask_jwt_extended import jwt_required

from app.db import get_db
from app.errors import ForbiddenError, NotFoundError, ValidationError
from app.serializers import document_dict
from app.utils.activity_log import write_audit
from app.utils.auth import current_user
from app.utils.file_handler import delete_file, resolve_path, save_evidence
from app.utils.helpers import clean_str, now_utc
from app.utils.responses import success

documents_bp = Blueprint("documents", __name__, url_prefix="/api/documents")

DOCUMENT_CATEGORIES = {
    "Educational Qualification",
    "Work Experience",
    "Research Publication",
    "Workshop / FDP",
    "Teaching Material",
    "Patent / Project",
    "Other Academic Record",
}


@documents_bp.get("")
@jwt_required()
def list_documents():
    user = current_user()
    query = {"faculty_id": user["_id"]}
    activity_id = request.args.get("activityId")
    if activity_id:
        try:
            query["activity_id"] = ObjectId(activity_id)
        except Exception as exc:  # noqa: BLE001
            raise ValidationError("Invalid activity id.") from exc
    documents = list(
        get_db().documents.find(query).sort([("upload_date", -1), ("_id", -1)])
    )
    return jsonify([document_dict(item) for item in documents])


@documents_bp.post("/upload")
@jwt_required()
def upload_document():
    user = current_user()
    db = get_db()
    title = clean_str(request.form.get("title"), "Document title", required=True, max_length=200)
    category = clean_str(
        request.form.get("category"), "Document category", required=True, max_length=100
    )
    if category not in DOCUMENT_CATEGORIES:
        raise ValidationError(
            "Document category must be one of: " + ", ".join(sorted(DOCUMENT_CATEGORIES)) + "."
        )

    activity = None
    activity_id = request.form.get("activityId")
    if activity_id:
        try:
            activity = db.activities.find_one(
                {"_id": ObjectId(activity_id), "faculty_id": user["_id"]}
            )
        except Exception as exc:  # noqa: BLE001
            raise ValidationError("Invalid activity id.") from exc
        if not activity:
            raise NotFoundError("Activity not found.")

    file_storage = request.files.get("file")
    stored = save_evidence(file_storage, user["_id"])
    now = now_utc()
    doc = {
        **stored,
        "faculty_id": user["_id"],
        "department_id": user.get("department_id"),
        "activity_id": activity["_id"] if activity else None,
        "title": title,
        "category": category,
        "verification_status": "Pending",
        "remarks": "",
        "upload_date": now,
        "uploaded_by_user_id": user["_id"],
        "verified_by_user_id": None,
        "verified_at": None,
        "created_at": now,
        "updated_at": now,
    }
    doc["_id"] = db.documents.insert_one(doc).inserted_id
    if activity:
        db.activities.update_one(
            {"_id": activity["_id"]},
            {
                "$set": {
                    "document_id": doc["_id"],
                    "updated_at": now,
                }
            },
        )
    write_audit(user, "DOCUMENT_UPLOADED", f"{title} ({stored['original_filename']})")
    return success(document_dict(doc), "Document uploaded successfully.", 201)


def _owned_document(document_id, user):
    try:
        document = get_db().documents.find_one(
            {"_id": ObjectId(str(document_id)), "faculty_id": user["_id"]}
        )
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid document id.") from exc
    if not document:
        raise NotFoundError("Document not found.")
    return document


@documents_bp.delete("/<document_id>")
@jwt_required()
def delete_document(document_id):
    user = current_user()
    document = _owned_document(document_id, user)
    db = get_db()
    db.documents.delete_one({"_id": document["_id"]})
    db.activities.update_many(
        {"document_id": document["_id"]}, {"$set": {"document_id": None}}
    )
    delete_file(document.get("file_path"))
    write_audit(user, "DOCUMENT_DELETED", document.get("original_filename"))
    return success(message="Document deleted successfully.")


@documents_bp.get("/<document_id>/download")
@jwt_required()
def download_document(document_id):
    user = current_user()
    db = get_db()
    try:
        document = db.documents.find_one({"_id": ObjectId(str(document_id))})
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid document id.") from exc
    if not document:
        raise NotFoundError("Document not found.")

    allowed = document.get("faculty_id") == user["_id"] or user.get("role") == "admin"
    if not allowed and user.get("role") == "hod":
        allowed = document.get("department_id") == user.get("department_id")
    if not allowed:
        raise ForbiddenError("You cannot access this document.")

    path = resolve_path(document.get("file_path"))
    if not path:
        raise NotFoundError("The stored file is missing.")
    return send_file(
        path,
        mimetype=document.get("file_type") or "application/octet-stream",
        as_attachment=True,
        download_name=document.get("original_filename") or "document",
    )
