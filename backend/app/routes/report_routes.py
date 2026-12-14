"""Faculty report preview and PDF routes."""
from __future__ import annotations

from flask import Blueprint, jsonify, request, send_file
from flask_jwt_extended import jwt_required

from app.errors import ValidationError
from app.services.reports import build_faculty_report, render_pdf
from app.utils.auth import current_user, role_required
from app.utils.responses import success

reports_bp = Blueprint("reports", __name__, url_prefix="/api/reports")

FACULTY_REPORT_TYPES = {
    "faculty-api",
    "academic-year",
    "category-wise",
    "activity-wise",
    "verification",
}


def _bundle(user, report_type, year_label):
    if report_type not in FACULTY_REPORT_TYPES:
        raise ValidationError(
            "Report type must be one of: " + ", ".join(sorted(FACULTY_REPORT_TYPES)) + "."
        )
    return build_faculty_report(user, report_type, year_label)


@reports_bp.get("/preview")
@jwt_required()
@role_required("faculty")
def preview():
    user = current_user()
    bundle = _bundle(
        user, request.args.get("type", "faculty-api"), request.args.get("academicYear")
    )
    return jsonify(bundle["preview"])


@reports_bp.get("/download")
@jwt_required()
@role_required("faculty")
def download():
    user = current_user()
    bundle = _bundle(
        user, request.args.get("type", "faculty-api"), request.args.get("academicYear")
    )
    buffer = render_pdf(bundle)
    preview = bundle["preview"]
    filename = f"{preview.get('reportType', 'faculty-api')}_{preview.get('academicYear', 'year')}.pdf"
    return send_file(
        buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename,
    )
