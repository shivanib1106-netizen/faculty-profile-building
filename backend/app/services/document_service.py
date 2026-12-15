"""Shared helpers for listing and verifying supporting documents."""
from __future__ import annotations

import re

from bson import ObjectId

from app.db import get_db
from app.errors import ForbiddenError, ValidationError
from app.serializers import document_dict
from app.utils.activity_log import notify, write_audit
from app.utils.helpers import clean_str, iso_datetime, now_utc, object_id_str

DOCUMENT_STATUSES = {"Pending", "Verified", "Rejected"}


def _search_pattern(text):
    return {"$regex": re.escape(text), "$options": "i"}


def build_document_query(db=None, args=None, base=None, faculty_scope=None):
    """Translate supported filter parameters into a Mongo document query.

    ``faculty_scope`` optionally limits the query to a set of faculty ids
    (used by the HOD routes). A faculty filter outside that scope is rejected
    so that HODs cannot inspect another department's evidence.
    """
    db = db if db is not None else get_db()
    args = args or {}
    query = dict(base or {})

    status = str(args.get("status") or "").strip().title()
    if status and status.lower() != "all":
        if status not in DOCUMENT_STATUSES:
            raise ValidationError(
                "Document status must be Pending, Verified or Rejected."
            )
        query["verification_status"] = status

    category = clean_str(args.get("category"), "Document category", max_length=100)
    if category and category.lower() != "all":
        query["category"] = category

    faculty_id = str(args.get("facultyId") or "").strip()
    if faculty_id:
        try:
            object_id = ObjectId(faculty_id)
        except Exception as exc:  # noqa: BLE001
            raise ValidationError("Invalid faculty id.") from exc
        if faculty_scope is not None and object_id not in set(faculty_scope):
            raise ForbiddenError("This faculty member belongs to another department.")
        query["faculty_id"] = object_id

    search = clean_str(args.get("search"), "Search", max_length=100)
    if search:
        pattern = _search_pattern(search)
        clauses = [
            {"title": pattern},
            {"original_filename": pattern},
            {"category": pattern},
        ]
        matching_faculty = [
            row["_id"]
            for row in db.users.find(
                {"$or": [{"name": pattern}, {"employee_id": pattern}]}, {"_id": 1}
            ).limit(500)
        ]
        if matching_faculty:
            clauses.append({"faculty_id": {"$in": matching_faculty}})
        query["$or"] = clauses

    return query


def document_context(document, db=None):
    """Return the canonical document payload plus faculty/activity context."""
    db = db if db is not None else get_db()
    payload = document_dict(document)

    faculty = None
    if document.get("faculty_id"):
        faculty = db.users.find_one({"_id": document["faculty_id"]})
    department = None
    if (faculty or {}).get("department_id"):
        department = db.departments.find_one({"_id": faculty["department_id"]})
    activity = None
    if document.get("activity_id"):
        activity = db.activities.find_one({"_id": document["activity_id"]})
    verifier = None
    if document.get("verified_by_user_id"):
        verifier = db.users.find_one({"_id": document["verified_by_user_id"]})

    payload.update(
        {
            "facultyId": object_id_str(document.get("faculty_id")),
            "faculty_id": object_id_str(document.get("faculty_id")),
            "facultyName": (faculty or {}).get("name") or (faculty or {}).get("username"),
            "facultyEmail": (faculty or {}).get("email"),
            "employeeId": (faculty or {}).get("employee_id"),
            "department": (department or {}).get("name"),
            "departmentId": object_id_str((faculty or {}).get("department_id")),
            "activityTitle": (activity or {}).get("title"),
            "activityId": object_id_str(document.get("activity_id")),
            "verifiedByName": (verifier or {}).get("name"),
            "uploadedAt": iso_datetime(document.get("upload_date")),
            "verifiedAt": iso_datetime(document.get("verified_at")),
        }
    )
    return payload


def apply_document_verification(document, actor, status, remarks):
    """Persist a verification decision, notify the owner and write an audit log."""
    status = str(status or "").strip().title()
    if status not in {"Verified", "Rejected"}:
        raise ValidationError("Status must be Verified or Rejected.")
    remarks = clean_str(remarks, "Remarks", max_length=2000)
    if status == "Rejected" and not remarks:
        raise ValidationError("Remarks are mandatory when rejecting a document.")

    db = get_db()
    now = now_utc()
    db.documents.update_one(
        {"_id": document["_id"]},
        {
            "$set": {
                "verification_status": status,
                "remarks": remarks,
                "verified_by_user_id": actor["_id"],
                "verified_at": now,
                "updated_at": now,
            }
        },
    )
    updated = db.documents.find_one({"_id": document["_id"]})

    owner = db.users.find_one({"_id": document.get("faculty_id")})
    if owner:
        label = document.get("title") or document.get("original_filename") or "document"
        notify(
            owner["_id"],
            f"Document {status}",
            f"Your supporting document '{label}' was {status.lower()}."
            + (f" Remarks: {remarks}" if remarks else ""),
            "approval" if status == "Verified" else "remarks",
            link="/faculty/documents",
        )

    write_audit(
        actor,
        f"DOCUMENT_{status.upper()}",
        f"{document.get('title') or document.get('original_filename') or 'Document'}"
        f" ({(owner or {}).get('employee_id') or 'unknown'})",
        {"remarks": remarks, "document_id": object_id_str(document["_id"])},
    )
    return updated
