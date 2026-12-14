"""Helpers shared by the activity, HOD and scoring routes."""
from __future__ import annotations

from datetime import datetime

from bson import ObjectId

from app.db import get_db
from app.errors import NotFoundError, ValidationError
from app.utils.helpers import (
    clean_str,
    date_to_bson,
    now_utc,
    parse_date,
    parse_float,
)

CATEGORY_KEYS = {
    "cat1": "CATEGORY_I",
    "cat2": "CATEGORY_II",
    "cat3": "CATEGORY_III",
    "category i": "CATEGORY_I",
    "category ii": "CATEGORY_II",
    "category iii": "CATEGORY_III",
    "category_i": "CATEGORY_I",
    "category_ii": "CATEGORY_II",
    "category_iii": "CATEGORY_III",
}

STATUS_MAP = {
    "draft": "Draft",
    "pending": "Pending",
    "submitted": "Pending",
    "approved": "Approved",
    "rejected": "Rejected",
}

# Fields with first-class storage columns.  Everything else is kept in the
# activity's ``additional_data`` document so category-specific form fields are
# preserved without schema changes.
GENERIC_KEYS = {
    "category",
    "categorykey",
    "categoryKey",
    "categoryId",
    "category_id",
    "academicYear",
    "academicYearId",
    "academic_year_id",
    "activityType",
    "activity_type",
    "title",
    "description",
    "details",
    "activityDate",
    "activity_date",
    "durationOrUnits",
    "duration_or_units",
    "status",
    "documentId",
    "document_id",
    "documentName",
    "document_name",
    "remarks",
    "submissionDate",
    "submitted_at",
}


def normalize_status(value, default="Draft"):
    if value in (None, ""):
        return default
    return STATUS_MAP.get(str(value).strip().lower(), "Draft")


def resolve_category(value, db=None):
    """Resolve a category by key, code, name, short name or ObjectId."""
    db = db if db is not None else get_db()
    if value in (None, ""):
        raise ValidationError("Category is required.")
    text = str(value).strip()
    code = CATEGORY_KEYS.get(text.lower())
    if code:
        category = db.activity_categories.find_one({"category_code": code})
        if category:
            return category
    try:
        category = db.activity_categories.find_one({"_id": ObjectId(text)})
        if category:
            return category
    except Exception:  # noqa: BLE001
        pass
    category = db.activity_categories.find_one(
        {
            "$or": [
                {"category_code": text.upper()},
                {"name": text},
                {"short_name": text},
            ]
        }
    )
    if not category:
        raise ValidationError("Unknown activity category.")
    return category


def resolve_year(value, db=None, required=False):
    """Resolve an academic year by label, ObjectId or the active year."""
    db = db if db is not None else get_db()
    if value in (None, "", "all"):
        year = db.academic_years.find_one({"is_active": True})
        if not year:
            year = db.academic_years.find_one(sort=[("start_date", -1)])
        if not year and required:
            raise ValidationError("No academic year is configured.")
        return year
    text = str(value).strip()
    try:
        year = db.academic_years.find_one({"_id": ObjectId(text)})
        if year:
            return year
    except Exception:  # noqa: BLE001
        pass
    year = db.academic_years.find_one({"year_label": text})
    if not year and required:
        raise NotFoundError("Academic year not found.")
    return year


def get_owned_document(document_id, user_id, db=None):
    db = db if db is not None else get_db()
    if not document_id:
        return None
    try:
        document = db.documents.find_one(
            {"_id": ObjectId(str(document_id)), "faculty_id": ObjectId(str(user_id))}
        )
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid document id.") from exc
    if not document:
        raise ValidationError("The selected supporting document was not found.")
    return document


def _optional_float(value, field):
    if value in (None, ""):
        return None
    try:
        return parse_float(value, field, minimum=0)
    except ValidationError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ValidationError(f"{field} must be a non-negative number.") from exc


def build_activity_document(payload, faculty, *, existing=None):
    """Convert a camelCase/category-specific payload into a Mongo document."""
    db = get_db()
    existing = existing or {}
    additional = dict(existing.get("additional_data") or {})

    category = resolve_category(
        payload.get("categoryKey")
        or payload.get("category")
        or payload.get("categoryId")
        or payload.get("category_id")
        or existing.get("category_id")
    )
    year = resolve_year(
        payload.get("academicYear")
        or payload.get("academicYearId")
        or payload.get("academic_year_id")
        or existing.get("academic_year_id"),
        required=True,
    )

    title = clean_str(
        payload.get("title", existing.get("title")),
        "Activity title",
        required=True,
        max_length=300,
    )
    activity_type = clean_str(
        payload.get("activityType", payload.get("activity_type", existing.get("activity_type"))),
        "Activity type",
        required=True,
        max_length=150,
    )
    description = clean_str(
        payload.get("details", payload.get("description", existing.get("description"))),
        "Details",
        max_length=8000,
    )
    activity_date = parse_date(
        payload.get("activityDate", payload.get("activity_date", existing.get("activity_date"))),
        "Activity date",
    )

    units = payload.get("durationOrUnits", payload.get("duration_or_units"))
    if units in (None, ""):
        units = existing.get("duration_or_units", 1)
    unit_value = _optional_float(units, "Duration / units")
    if unit_value is None:
        unit_value = 1

    # Preserve category-specific fields verbatim.
    for key, value in payload.items():
        if key not in GENERIC_KEYS:
            additional[key] = value
    # Also accept an explicit additionalData object.
    extra = payload.get("additionalData") or payload.get("additional_data")
    if isinstance(extra, dict):
        additional.update(extra)

    document_id = payload.get("documentId", payload.get("document_id"))
    if document_id not in (None, ""):
        document = get_owned_document(document_id, faculty["_id"], db)
        document_id = document["_id"]
        additional["documentName"] = payload.get("documentName") or document.get(
            "original_filename"
        )
    else:
        document_id = existing.get("document_id")

    status = normalize_status(payload.get("status"), existing.get("status") or "Draft")
    now = now_utc()
    return {
        "faculty_id": faculty["_id"],
        "department_id": faculty.get("department_id"),
        "category_id": category["_id"],
        "category_code": category.get("category_code"),
        "category_name": category.get("name"),
        "academic_year_id": year["_id"],
        "academic_year_label": year.get("year_label"),
        "activity_type": activity_type,
        "title": title,
        "description": description,
        "activity_date": date_to_bson(activity_date),
        "duration_or_units": unit_value,
        "status": status,
        "document_id": document_id,
        "additional_data": additional,
        "updated_at": now,
    }


def apply_activity_filters(query, args, faculty_ids=None):
    """Apply contract query parameters to an activity Mongo query."""
    db = get_db()
    status = args.get("status")
    if status and status != "all":
        query["status"] = normalize_status(status)
    category = args.get("category")
    if category and category != "all":
        resolved = resolve_category(category)
        query["category_code"] = resolved.get("category_code")
    year = args.get("academicYear")
    if year and year != "all":
        resolved = resolve_year(year)
        if resolved:
            query["academic_year_id"] = resolved["_id"]
    search = clean_str(args.get("search"), "Search", max_length=200)
    if search:
        import re

        pattern = re.compile(re.escape(search), re.IGNORECASE)
        query["$or"] = [
            {"title": pattern},
            {"activity_type": pattern},
            {"description": pattern},
            {"additional_data.journalOrPublisher": pattern},
        ]
    if faculty_ids is not None:
        query["faculty_id"] = {"$in": faculty_ids}
    return query
