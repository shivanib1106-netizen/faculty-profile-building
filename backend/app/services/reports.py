"""Report previews and server-side PDF generation.

The React client only displays the preview object and downloads the PDF bytes;
no scoring arithmetic happens in the browser.
"""
from __future__ import annotations

from datetime import datetime
from io import BytesIO

from bson import ObjectId
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.db import get_db
from app.serializers import activity_dict, profile_dict
from app.services.activity_service import resolve_year
from app.services.calculation_service import (
    calculate_for_faculty,
    frontend_score_object,
    get_latest_official,
    get_settings,
    score_from_persisted,
)
from app.utils.helpers import iso_datetime, now_utc

STATUS_ORDER = {"Approved": 3, "Pending": 2, "Rejected": 1, "Draft": 0}


def _faculty(user, db=None):
    db = db if db is not None else get_db()
    return db.faculty_profiles.find_one({"user_id": user["_id"]}) or {}


def _department_name(department):
    return (department or {}).get("name") or "Not assigned"


def _score_for(faculty, year, db=None):
    db = db if db is not None else get_db()
    official = get_latest_official(faculty["_id"], year["_id"], db)
    if official:
        return score_from_persisted(official, year.get("year_label"))
    try:
        result = calculate_for_faculty(
            faculty["_id"],
            year["_id"],
            calculation_type="ALL_ACTIVITIES",
            user_id=faculty["_id"],
            save_history=False,
        )
    except Exception:  # noqa: BLE001
        return None
    if not result.get("activities_breakdown"):
        return None
    return frontend_score_object(result, year.get("year_label"))


def _category_scores(score):
    categories = (score or {}).get("categories") or []
    by_key = {item.get("key"): item for item in categories}
    return (
        (by_key.get("cat1") or {}).get("finalScore", 0),
        (by_key.get("cat2") or {}).get("finalScore", 0),
        (by_key.get("cat3") or {}).get("finalScore", 0),
    )


def _activities_for(query, db=None):
    db = db if db is not None else get_db()
    return list(
        db.activities.find(query).sort(
            [("activity_date", -1), ("created_at", -1), ("_id", -1)]
        )
    )


def _base_preview(report_type, year, scope, institution):
    return {
        "reportType": report_type,
        "academicYear": (year or {}).get("year_label"),
        "generatedAt": iso_datetime(now_utc()),
        "institution": institution,
        "status": "Ready",
        "scope": scope,
    }


def _bundle(preview, title, headers, rows, notes=None):
    return {
        "preview": preview,
        "title": title,
        "headers": headers,
        "rows": rows,
        "notes": notes or [],
    }


# --------------------------------------------------------------------- faculty
def build_faculty_report(faculty, report_type, year_label=None):
    db = get_db()
    year = resolve_year(year_label, db, required=True)
    department = db.departments.find_one({"_id": faculty.get("department_id")}) or {}
    profile = _faculty(faculty, db)
    settings = get_settings(db)
    score = _score_for(faculty, year, db)
    cat1, cat2, cat3 = _category_scores(score)
    activities = _activities_for(
        {"faculty_id": faculty["_id"], "academic_year_id": year["_id"]}, db
    )

    preview = _base_preview(
        report_type, year, "faculty", settings.get("institution_name")
    )
    preview.update(
        {
            "facultyName": faculty.get("name") or faculty.get("username"),
            "employeeId": faculty.get("employee_id"),
            "department": department.get("name"),
            "category1Score": cat1,
            "category2Score": cat2,
            "category3Score": cat3,
            "totalScore": (score or {}).get("overallScore", {}).get("finalAccepted", 0),
            "summaryNotes": (
                "Scores are UGC 2018 Academic/Research Score values returned by the "
                "backend. A provisional score includes pending items; an official "
                "score only includes HOD-approved activities with verified evidence."
            ),
        }
    )

    headers = ["Activity", "Category", "Type", "Date", "Status", "Final points"]
    rows = []
    for activity in activities:
        item = activity_dict(activity, db)
        rows.append(
            [
                item.get("title") or "",
                item.get("category") or "",
                item.get("activityType") or "",
                item.get("activityDate") or "",
                item.get("status") or "",
                item.get("final_score", 0),
            ]
        )

    if report_type == "category-wise":
        headers = ["Category", "Activities", "Claimed", "Eligible", "Final"]
        rows = [
            [
                category.get("title"),
                category.get("totalActivities", 0),
                category.get("rawScore", 0),
                category.get("eligibleScore", 0),
                category.get("finalScore", 0),
            ]
            for category in (score or {}).get("categories", [])
        ]
    elif report_type == "verification":
        headers = ["Activity", "Category", "Status", "Remarks", "Verified by", "Verified at"]
        rows = [
            [
                item.get("title") or "",
                item.get("category") or "",
                item.get("status") or "",
                item.get("remarks") or "",
                item.get("verifiedBy") or "",
                item.get("verified_at") or "",
            ]
            for item in [activity_dict(activity, db) for activity in activities]
        ]

    notes = []
    if score is None:
        notes.append("No calculated score is available for this academic year yet.")
    notes.extend((score or {}).get("warnings", []))
    return _bundle(preview, f"Faculty API Report - {preview['academicYear']}", headers, rows, notes)


# ------------------------------------------------------------------ department
def build_department_report(department, report_type, year_label=None):
    db = get_db()
    year = resolve_year(year_label, db, required=True)
    settings = get_settings(db)
    faculty_members = list(
        db.users.find(
            {"role": "faculty", "department_id": department["_id"]},
            sort=[("name", 1)],
        )
    )
    faculty_ids = [member["_id"] for member in faculty_members]
    activities = _activities_for(
        {"faculty_id": {"$in": faculty_ids}, "academic_year_id": year["_id"]}, db
    ) if faculty_ids else []

    preview = _base_preview(
        report_type, year, "department", settings.get("institution_name")
    )
    preview.update(
        {
            "department": department.get("name"),
            "facultyCount": len(faculty_members),
            "summaryNotes": "Generated from the department's activities for the selected year.",
        }
    )

    headers = ["Faculty", "Employee ID", "Submitted", "Approved", "Pending", "Score"]
    rows = []
    for member in faculty_members:
        member_activities = [item for item in activities if item.get("faculty_id") == member["_id"]]
        score = _score_for(member, year, db)
        rows.append(
            [
                member.get("name") or member.get("username"),
                member.get("employee_id"),
                sum(
                    1
                    for item in member_activities
                    if item.get("status") in {"Pending", "Approved", "Rejected"}
                ),
                sum(1 for item in member_activities if item.get("status") == "Approved"),
                sum(1 for item in member_activities if item.get("status") == "Pending"),
                (score or {}).get("overallScore", {}).get("finalAccepted", 0),
            ]
        )

    if report_type == "verification":
        headers = ["Faculty", "Activity", "Category", "Status", "Submitted", "Remarks"]
        rows = [
            [
                activity_dict(activity, db).get("facultyName"),
                activity_dict(activity, db).get("title"),
                activity_dict(activity, db).get("category"),
                activity_dict(activity, db).get("status"),
                activity_dict(activity, db).get("submissionDate") or "",
                activity_dict(activity, db).get("remarks") or "",
            ]
            for activity in activities
        ]
    elif report_type == "department-summary":
        headers = ["Metric", "Value"]
        rows = [
            ["Faculty members", len(faculty_members)],
            ["Total activities", len(activities)],
            ["Approved", sum(1 for item in activities if item.get("status") == "Approved")],
            ["Pending", sum(1 for item in activities if item.get("status") == "Pending")],
            ["Rejected", sum(1 for item in activities if item.get("status") == "Rejected")],
            ["Draft", sum(1 for item in activities if item.get("status") == "Draft")],
        ]

    return _bundle(
        preview,
        f"Department Report - {department.get('name')} - {preview['academicYear']}",
        headers,
        rows,
    )


# ----------------------------------------------------------------- institution
def build_institution_report(report_type, year_label=None):
    db = get_db()
    year = resolve_year(year_label, db, required=True)
    settings = get_settings(db)
    faculty_members = list(db.users.find({"role": "faculty"}, sort=[("name", 1)]))
    faculty_ids = [member["_id"] for member in faculty_members]
    activities = _activities_for(
        {"faculty_id": {"$in": faculty_ids}, "academic_year_id": year["_id"]}, db
    ) if faculty_ids else []
    departments = list(db.departments.find({}))

    preview = _base_preview(
        report_type, year, "institution", settings.get("institution_name")
    )
    preview.update(
        {
            "facultyCount": len(faculty_members),
            "institutionTotals": {
                "faculty": len(faculty_members),
                "departments": len(departments),
                "activities": len(activities),
            },
            "summaryNotes": "Institution-wide report generated from the selected academic year.",
        }
    )

    headers = ["Faculty", "Employee ID", "Department", "Approved", "Pending", "Score"]
    rows = []
    for member in faculty_members:
        department = db.departments.find_one({"_id": member.get("department_id")}) or {}
        member_activities = [item for item in activities if item.get("faculty_id") == member["_id"]]
        score = _score_for(member, year, db)
        rows.append(
            [
                member.get("name") or member.get("username"),
                member.get("employee_id"),
                department.get("name") or "Not assigned",
                sum(1 for item in member_activities if item.get("status") == "Approved"),
                sum(1 for item in member_activities if item.get("status") == "Pending"),
                (score or {}).get("overallScore", {}).get("finalAccepted", 0),
            ]
        )

    if report_type == "institution-summary":
        headers = ["Metric", "Value"]
        rows = [
            ["Faculty members", len(faculty_members)],
            ["Departments", len(departments)],
            ["Activities", len(activities)],
            ["Approved", sum(1 for item in activities if item.get("status") == "Approved")],
            ["Pending", sum(1 for item in activities if item.get("status") == "Pending")],
            ["Rejected", sum(1 for item in activities if item.get("status") == "Rejected")],
        ]
    elif report_type == "category-wise":
        by_category = {}
        for activity in activities:
            key = activity.get("category_name") or activity.get("category_code") or "Uncategorised"
            bucket = by_category.setdefault(key, {"total": 0, "approved": 0})
            bucket["total"] += 1
            if activity.get("status") == "Approved":
                bucket["approved"] += 1
        headers = ["Category", "Activities", "Approved"]
        rows = [[key, value["total"], value["approved"]] for key, value in by_category.items()]
    elif report_type == "verification":
        headers = ["Faculty", "Activity", "Category", "Status", "Submitted", "Remarks"]
        rows = []
        for activity in activities:
            item = activity_dict(activity, db)
            rows.append(
                [
                    item.get("facultyName"),
                    item.get("title"),
                    item.get("category"),
                    item.get("status"),
                    item.get("submissionDate") or "",
                    item.get("remarks") or "",
                ]
            )

    return _bundle(
        preview,
        f"Institution Report - {preview['academicYear']}",
        headers,
        rows,
    )


# ------------------------------------------------------------------------ PDF
def render_pdf(bundle):
    buffer = BytesIO()
    page_size = landscape(A4) if len(bundle.get("headers", [])) > 4 else A4
    document = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=14 * mm,
        leftMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=bundle.get("title", "Faculty Profile Report"),
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle", parent=styles["Title"], fontSize=16, leading=20
    )
    body_style = styles["BodyText"]
    small_style = ParagraphStyle("Small", parent=body_style, fontSize=8, leading=10)

    story = [Paragraph(bundle.get("title", "Faculty Profile Report"), title_style), Spacer(1, 6)]
    preview = bundle.get("preview") or {}
    meta = [
        f"Institution: {preview.get('institution') or '-'}",
        f"Academic year: {preview.get('academicYear') or '-'}",
        f"Generated: {preview.get('generatedAt') or '-'}",
    ]
    if preview.get("facultyName"):
        meta.append(
            f"Faculty: {preview.get('facultyName')} ({preview.get('employeeId') or '-'})"
        )
    if preview.get("department"):
        meta.append(f"Department: {preview.get('department')}")
    if preview.get("totalScore") is not None:
        meta.append(f"Total API score: {preview.get('totalScore')}")
    for line in meta:
        story.append(Paragraph(line, body_style))
    story.append(Spacer(1, 8))

    headers = bundle.get("headers") or []
    rows = bundle.get("rows") or []
    if headers:
        table_data = [[Paragraph(str(header), small_style) for header in headers]]
        for row in rows:
            table_data.append([Paragraph(str(value if value is not None else ""), small_style) for value in row])
        if not rows:
            table_data.append([Paragraph("No records found for this report.", small_style)] + [""] * (len(headers) - 1))
        table = Table(table_data, repeatRows=1, hAlign="LEFT")
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3a5f")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#b9c4d0")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f6fa")]),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(table)

    notes = bundle.get("notes") or []
    if notes:
        story.append(Spacer(1, 8))
        story.append(Paragraph("Notes", styles["Heading3"]))
        for note in notes:
            story.append(Paragraph(f"- {note}", small_style))

    story.append(Spacer(1, 10))
    story.append(
        Paragraph(
            "Generated by the Faculty Profile Builder API using UGC 2018 Table 2 rules. "
            "The frontend does not recalculate any score.",
            small_style,
        )
    )
    document.build(story)
    buffer.seek(0)
    return buffer
