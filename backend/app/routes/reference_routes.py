"""Reference data endpoints shared by every authenticated role."""
from __future__ import annotations

from flask import Blueprint, current_app, jsonify
from flask_jwt_extended import jwt_required

from app.db import get_db
from app.serializers import category_dict, year_dict

reference_bp = Blueprint("reference", __name__, url_prefix="/api")


@reference_bp.get("/academic-years")
@jwt_required()
def academic_years():
    years = list(get_db().academic_years.find({}).sort([("start_date", -1)]))
    return jsonify([year_dict(item) for item in years])


@reference_bp.get("/activity-categories")
@jwt_required()
def activity_categories():
    categories = list(get_db().activity_categories.find({}).sort([("category_code", 1)]))
    return jsonify([category_dict(item) for item in categories])


@reference_bp.get("/config/upload")
@jwt_required()
def upload_config():
    allowed = current_app.config.get("ALLOWED_EXTENSIONS", {"pdf", "jpg", "jpeg", "png"})
    if isinstance(allowed, str):
        allowed = [item.strip().lower() for item in allowed.split(",") if item.strip()]
    else:
        allowed = sorted(allowed)
    return jsonify(
        {
            "maxUploadSizeMb": current_app.config.get("MAX_CONTENT_LENGTH", 16 * 1024 * 1024)
            // (1024 * 1024),
            "allowedFileTypes": allowed,
            "allowedMimeTypes": sorted(
                current_app.config.get(
                    "ALLOWED_MIME_TYPES", {"application/pdf", "image/jpeg", "image/png"}
                )
            ),
        }
    )
