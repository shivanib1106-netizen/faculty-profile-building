"""Small, dependency-free helpers shared by routes and services."""
from __future__ import annotations

import re
from datetime import date, datetime, timezone

from bson import ObjectId

from app.errors import ApiError, ValidationError

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ACADEMIC_YEAR = re.compile(r"^\d{4}-\d{4}$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def now_utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def utc_today():
    return now_utc().date()


def parse_object_id(value, field="id"):
    try:
        return ObjectId(str(value))
    except Exception as exc:  # noqa: BLE001
        raise ApiError(f"Invalid {field}.", 400) from exc


def parse_date(value, field="date", required=False):
    if value in (None, "", "null"):
        if required:
            raise ValidationError(f"{field} is required.")
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if ISO_DATE.match(text):
        try:
            return datetime.strptime(text, "%Y-%m-%d").date()
        except ValueError as exc:
            raise ValidationError(f"{field} must be a valid YYYY-MM-DD date.") from exc
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError as exc:
        raise ValidationError(f"{field} must be a valid YYYY-MM-DD date.") from exc


def date_to_bson(value):
    """Store dates as midnight UTC datetimes so Mongo comparisons work."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value
    parsed = parse_date(value)
    return datetime(parsed.year, parsed.month, parsed.day)


def iso_date(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]


def iso_datetime(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return str(value)


def object_id_str(value):
    return str(value) if isinstance(value, ObjectId) else value


def serialize(value):
    """Recursively convert BSON values into JSON-safe primitives."""
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        return iso_datetime(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): serialize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [serialize(item) for item in value]
    return value


def clean_str(value, field, required=False, max_length=None, default=""):
    if value is None:
        value = ""
    text = str(value).strip()
    if required and not text:
        raise ValidationError(f"{field} is required.")
    if max_length and len(text) > max_length:
        raise ValidationError(f"{field} must not exceed {max_length} characters.")
    return text or default


def parse_float(value, field, required=False, minimum=None, maximum=None):
    if value in (None, "", "null"):
        if required:
            raise ValidationError(f"{field} is required.")
        return None
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field} must be numeric.") from exc
    if minimum is not None and number < minimum:
        raise ValidationError(f"{field} must be at least {minimum}.")
    if maximum is not None and number > maximum:
        raise ValidationError(f"{field} must not exceed {maximum}.")
    return number


def parse_bool(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def validate_email(value):
    email = clean_str(value, "Email", required=True, max_length=120).lower()
    if not EMAIL.match(email):
        raise ValidationError("Enter a valid email address.")
    return email


def normalize_academic_year(value):
    text = clean_str(value, "Academic year", required=True, max_length=9)
    if not ACADEMIC_YEAR.match(text):
        raise ValidationError("Academic year must use the YYYY-YYYY format.")
    start, end = (int(part) for part in text.split("-"))
    if end != start + 1:
        raise ValidationError("Academic year must span consecutive years (for example 2026-2027).")
    return text


def paginate(cursor, page, per_page):
    page = max(1, int(page or 1))
    per_page = min(200, max(1, int(per_page or 50)))
    total = cursor.count_documents({}) if hasattr(cursor, "count_documents") else None
    items = list(cursor.skip((page - 1) * per_page).limit(per_page))
    return items, total, page, per_page
