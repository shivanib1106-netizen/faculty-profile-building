"""Seed reference data, UGC rules and optional demonstration accounts.

Run from the ``backend`` directory:

    python seed.py
    flask --app run.py seed-db

The seeder is idempotent.  It never overwrites existing user accounts or
administrator-edited scoring rules; it only fills in missing baseline data.
"""
from __future__ import annotations

import hashlib
import os
import sys
from datetime import datetime

from bson import ObjectId
from werkzeug.security import generate_password_hash

from app.config import basedir
from app.db import get_db, init_mongo
from app.services.ugc_rules import seed_ugc_rules
from app.utils.helpers import now_utc

DEMO_PASSWORD = "Demo@123"

DEPARTMENTS = [
    ("CSE", "Computer Science and Engineering"),
    ("ECE", "Electronics and Communication Engineering"),
    ("ME", "Mechanical Engineering"),
    ("CE", "Civil Engineering"),
    ("MBA", "Department of Management Studies"),
]

ACADEMIC_YEARS = [
    ("2024-2025", "2024-07-01", "2025-06-30", "2025-04-30", "Archived", False),
    ("2025-2026", "2025-07-01", "2026-06-30", "2026-04-30", "Archived", False),
    ("2026-2027", "2026-07-01", "2027-06-30", "2027-04-30", "Active", True),
]

CATEGORIES = [
    (
        "cat1",
        "CATEGORY_I",
        "Category I - Teaching, Learning and Evaluation",
        "Category I",
        [
            "Teaching Workload",
            "Teaching Materials Preparation",
            "Innovative Teaching Methods",
            "Curriculum Development / BOS",
            "Examination Duties (Invigilation/Squad)",
            "Evaluation & Paper Assessment",
            "Student Mentoring & Advising",
            "Other Approved Teaching Activities",
        ],
    ),
    (
        "cat2",
        "CATEGORY_II",
        "Category II - Co-curricular, Extension and Professional Development",
        "Category II",
        [
            "Workshops & FDPs",
            "Extension Activities",
            "Community Engagement",
            "NSS and NCC Activities",
            "Seminars & Symposia",
            "National / International Conferences",
            "Professional Development Programmes",
            "Institutional Responsibilities (Dean, HOD, Coordinator)",
        ],
    ),
    (
        "cat3",
        "CATEGORY_III",
        "Category III - Research and Academic Contributions",
        "Category III",
        [
            "Research Publications",
            "Books and Book Chapters",
            "Patents",
            "Research Projects",
            "Research Guidance",
            "Conference Presentations",
            "Research Awards & Fellowships",
            "Consultancy Projects",
            "Other Approved Research Contributions",
        ],
    ),
]


def _date(value):
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d")


def _ensure_departments(db):
    for code, name in DEPARTMENTS:
        db.departments.update_one(
            {"code": code},
            {
                "$setOnInsert": {
                    "code": code,
                    "name": name,
                    "description": f"{name} department",
                    "hod_name": "",
                    "active_status": "Active",
                    "created_at": now_utc(),
                    "updated_at": now_utc(),
                }
            },
            upsert=True,
        )


def _ensure_years(db):
    for label, start, end, deadline, status, is_active in ACADEMIC_YEARS:
        db.academic_years.update_one(
            {"year_label": label},
            {
                "$setOnInsert": {
                    "year_label": label,
                    "start_date": _date(start),
                    "end_date": _date(end),
                    "submission_deadline": _date(deadline),
                    "status": status,
                    "is_active": is_active,
                    "created_at": now_utc(),
                    "updated_at": now_utc(),
                }
            },
            upsert=True,
        )


def _ensure_categories(db):
    for key, code, name, short_name, types in CATEGORIES:
        db.activity_categories.update_one(
            {"category_code": code},
            {
                "$setOnInsert": {
                    "category_key": key,
                    "category_code": code,
                    "name": name,
                    "short_name": short_name,
                    "description": name,
                    "status": "Active",
                    "activity_types": types,
                    "max_score_limit": None,
                    "min_score_required": None,
                    "created_at": now_utc(),
                    "updated_at": now_utc(),
                }
            },
            upsert=True,
        )


def _ensure_settings(db):
    db.system_settings.update_one(
        {"_id": "global"},
        {
            "$setOnInsert": {
                "institution_name": "College of Engineering & Technology",
                "support_email": "api-cell@college.edu",
                "allow_self_registration": True,
                "require_hod_remarks_on_rejection": True,
                "max_upload_size_mb": 10,
                "allowed_file_types": ["pdf", "jpg", "jpeg", "png"],
                "active_framework_id": "ugc-2018-ars",
                "active_profile_id": "institutional-review",
                "created_at": now_utc(),
            }
        },
        upsert=True,
    )


def _ensure_user(db, *, name, employee_id, email, role, department_code, designation, password):
    existing = db.users.find_one({"email": email})
    if existing:
        return existing, False
    department = db.departments.find_one({"code": department_code}) if department_code else None
    now = now_utc()
    doc = {
        "name": name,
        "username": employee_id.lower(),
        "employee_id": employee_id.upper(),
        "email": email.lower(),
        "phone": "",
        "role": role,
        "department_id": department["_id"] if department else None,
        "designation": designation,
        "password_hash": generate_password_hash(password),
        "is_active": True,
        "institution_name": "College of Engineering & Technology",
        "created_at": now,
        "updated_at": now,
    }
    doc["_id"] = db.users.insert_one(doc).inserted_id
    if role in {"faculty", "hod"}:
        parts = name.split(" ", 1)
        db.faculty_profiles.insert_one(
            {
                "user_id": doc["_id"],
                "employee_id": doc["employee_id"],
                "first_name": parts[0],
                "last_name": parts[1] if len(parts) > 1 else "",
                "department_id": doc["department_id"],
                "designation": designation,
                "discipline_group": "science",
                "created_at": now,
                "updated_at": now,
            }
        )
    return doc, True


def _write_demo_pdf(path, title):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    pdf = canvas.Canvas(path, pagesize=A4)
    pdf.setTitle(title)
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(72, 770, "Supporting Evidence (Demo)")
    pdf.setFont("Helvetica", 11)
    pdf.drawString(72, 740, title)
    pdf.drawString(72, 720, "Seeded demonstration document - not an official certificate.")
    pdf.save()


def _evidence_document(db, faculty, activity, label):
    try:
        from flask import current_app

        upload_root = current_app.config["UPLOAD_FOLDER"]
    except Exception:  # noqa: BLE001
        upload_root = os.path.join(basedir, "uploads")
    folder = os.path.join(upload_root, str(faculty["_id"]))
    stored_name = f"demo_{activity['_id']}.pdf"
    path = os.path.join(folder, stored_name)
    _write_demo_pdf(path, label)
    with open(path, "rb") as handle:
        content = handle.read()
    now = now_utc()
    doc = {
        "faculty_id": faculty["_id"],
        "department_id": faculty.get("department_id"),
        "activity_id": activity["_id"],
        "title": label,
        "category": "Research Publication",
        "original_filename": "demo_evidence.pdf",
        "stored_filename": stored_name,
        "file_path": path,
        "file_type": "application/pdf",
        "file_size": len(content),
        "checksum_sha256": hashlib.sha256(content).hexdigest(),
        "verification_status": "Verified",
        "remarks": "Seeded demonstration evidence.",
        "upload_date": now,
        "uploaded_by_user_id": faculty["_id"],
        "verified_by_user_id": None,
        "verified_at": now,
        "created_at": now,
        "updated_at": now,
    }
    doc["_id"] = db.documents.insert_one(doc).inserted_id
    db.activities.update_one({"_id": activity["_id"]}, {"$set": {"document_id": doc["_id"]}})
    return doc


def _insert_activity(db, faculty, category, year, *, title, activity_type, status, extra=None, evidence=False):
    now = now_utc()
    doc = {
        "faculty_id": faculty["_id"],
        "department_id": faculty.get("department_id"),
        "category_id": category["_id"],
        "category_code": category["category_code"],
        "category_name": category["name"],
        "academic_year_id": year["_id"],
        "academic_year_label": year.get("year_label"),
        "activity_type": activity_type,
        "title": title,
        "description": extra.get("details", "") if extra else "",
        "activity_date": _date(extra.get("activityDate")) if extra and extra.get("activityDate") else now,
        "duration_or_units": 1,
        "status": status,
        "document_id": None,
        "additional_data": extra or {},
        "created_at": now,
        "updated_at": now,
    }
    if status == "Pending":
        doc["submitted_at"] = now
    doc["_id"] = db.activities.insert_one(doc).inserted_id
    if evidence:
        _evidence_document(db, faculty, doc, f"Evidence: {title}")
    return doc


def _seed_demo_activities(db):
    year = db.academic_years.find_one({"is_active": True})
    faculty = db.users.find_one({"email": "faculty@college.edu"})
    second = db.users.find_one({"email": "faculty2@college.edu"})
    cse = db.departments.find_one({"code": "CSE"})
    if not year or not faculty or not cse:
        return
    if db.activities.count_documents({"faculty_id": faculty["_id"]}) > 0:
        return

    category_i = db.activity_categories.find_one({"category_code": "CATEGORY_I"})
    category_iii = db.activity_categories.find_one({"category_code": "CATEGORY_III"})

    _insert_activity(
        db,
        faculty,
        category_iii,
        year,
        title="Deep Learning for Early Diagnosis of Diabetic Retinopathy",
        activity_type="Research Publications",
        status="Approved",
        evidence=True,
        extra={
            "publicationType": "Journal Article",
            "journalOrPublisher": "IEEE Access",
            "issnOrIsbn": "2169-3536",
            "indexing": "SCI / SCIE Indexed",
            "impactFactor": "1.8",
            "authorshipRole": "Sole Author",
            "authorCount": 1,
            "details": "Peer-reviewed journal article indexed in SCIE.",
            "activityDate": "2026-08-20",
        },
    )
    _insert_activity(
        db,
        faculty,
        category_iii,
        year,
        title="Applied Machine Learning in Healthcare",
        activity_type="Books and Book Chapters",
        status="Approved",
        evidence=True,
        extra={
            "publicationType": "Chapter in Edited Book",
            "journalOrPublisher": "Springer",
            "issnOrIsbn": "978-981-000000-0",
            "authorshipRole": "First Author",
            "authorCount": 2,
            "details": "Contributed chapter in an edited volume.",
            "activityDate": "2026-09-10",
        },
    )
    _insert_activity(
        db,
        faculty,
        category_iii,
        year,
        title="Ph.D. thesis supervision - awarded",
        activity_type="Research Guidance",
        status="Approved",
        evidence=True,
        extra={
            "guidanceDegree": "Ph.D.",
            "guidanceStatus": "Awarded",
            "supervisionRole": "Supervisor",
            "details": "Thesis awarded by the university.",
            "activityDate": "2026-10-05",
        },
    )
    _insert_activity(
        db,
        faculty,
        category_iii,
        year,
        title="Paper presentation at an international conference abroad",
        activity_type="Conference Presentations",
        status="Approved",
        evidence=True,
        extra={
            "conferenceLevel": "International (Abroad)",
            "role": "Paper Presentation",
            "details": "Presented a full paper in the conference proceedings.",
            "activityDate": "2026-09-25",
        },
    )
    _insert_activity(
        db,
        faculty,
        category_iii,
        year,
        title="AI-assisted diagnostic support system (seed grant)",
        activity_type="Research Projects",
        status="Approved",
        evidence=True,
        extra={
            "projectStatus": "Ongoing",
            "projectAmount": "24 Lakhs",
            "projectRole": "Principal Investigator",
            "details": "Funded research project.",
            "activityDate": "2026-07-15",
        },
    )
    _insert_activity(
        db,
        faculty,
        category_i,
        year,
        title="Flipped classroom module for CS701",
        activity_type="Innovative Teaching Methods",
        status="Approved",
        evidence=False,
        extra={
            "courseCode": "CS701",
            "semester": "Odd Semester",
            "details": "Designed and delivered a flipped classroom module.",
            "activityDate": "2026-08-05",
        },
    )
    _insert_activity(
        db,
        faculty,
        category_iii,
        year,
        title="Journal article awaiting verification",
        activity_type="Research Publications",
        status="Pending",
        evidence=False,
        extra={
            "publicationType": "Journal Article",
            "journalOrPublisher": "Elsevier",
            "impactFactor": "2.4",
            "authorshipRole": "First Author",
            "authorCount": 3,
            "details": "Submitted for departmental verification.",
            "activityDate": "2026-11-02",
        },
    )

    if second:
        _insert_activity(
            db,
            second,
            category_iii,
            year,
            title="Federated Learning for Privacy-Preserving Analytics",
            activity_type="Research Publications",
            status="Approved",
            evidence=True,
            extra={
                "publicationType": "Journal Article",
                "journalOrPublisher": "ACM Transactions",
                "impactFactor": "2.1",
                "authorshipRole": "First Author",
                "authorCount": 2,
                "details": "Peer-reviewed journal publication.",
                "activityDate": "2026-08-12",
            },
        )


def seed_database(app=None, demo=True, quiet=False):
    """Create baseline data.  Safe to call repeatedly."""
    if app is None:
        from flask import current_app

        app = current_app._get_current_object()
    if "mongo_db" not in app.extensions:
        init_mongo(app)
    db = app.extensions["mongo_db"]

    _ensure_departments(db)
    _ensure_years(db)
    _ensure_categories(db)
    _ensure_settings(db)
    seed_ugc_rules(db)

    if demo:
        _ensure_user(
            db,
            name="Admin Officer",
            employee_id="ADM001",
            email="admin@college.edu",
            role="admin",
            department_code=None,
            designation="System Administrator",
            password=DEMO_PASSWORD,
        )
        _ensure_user(
            db,
            name="Dr. Sunita Deshmukh",
            employee_id="FAC100",
            email="hod@college.edu",
            role="hod",
            department_code="CSE",
            designation="Associate Professor & Head",
            password=DEMO_PASSWORD,
        )
        _ensure_user(
            db,
            name="Dr. Ramesh Sharma",
            employee_id="FAC101",
            email="faculty@college.edu",
            role="faculty",
            department_code="CSE",
            designation="Associate Professor",
            password=DEMO_PASSWORD,
        )
        _ensure_user(
            db,
            name="Prof. Anjali Mehta",
            employee_id="FAC102",
            email="faculty2@college.edu",
            role="faculty",
            department_code="CSE",
            designation="Assistant Professor",
            password=DEMO_PASSWORD,
        )
        _ensure_user(
            db,
            name="Dr. Vivek Kulkarni",
            employee_id="FAC103",
            email="faculty3@college.edu",
            role="faculty",
            department_code="ECE",
            designation="Assistant Professor",
            password=DEMO_PASSWORD,
        )
        _seed_demo_activities(db)

    if not quiet:
        print("MongoDB seed complete.")
        print(f"Database: {db.name}")
        if demo:
            print(f"Demo password for all seeded accounts: {DEMO_PASSWORD}")
            print("  admin@college.edu (admin), hod@college.edu (hod), faculty@college.edu (faculty)")
    return db


def main():
    from app import create_app

    app = create_app("development")
    with app.app_context():
        seed_database(app=app, demo=True)


if __name__ == "__main__":
    main()
