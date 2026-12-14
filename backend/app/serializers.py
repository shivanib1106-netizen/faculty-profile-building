"""Canonical JSON serializers shared by all routes.

Every response keeps the camelCase keys required by the React client while also
exposing the snake_case keys used by the backend documentation and tests.
"""
from __future__ import annotations

from bson import ObjectId

from app.db import get_db
from app.utils.helpers import iso_date, iso_datetime, object_id_str


def _user(db, user_id):
    if not user_id:
        return None
    try:
        return db.users.find_one({"_id": ObjectId(str(user_id))})
    except Exception:  # noqa: BLE001
        return None


def _dept(db, department_id):
    if not department_id:
        return None
    try:
        return db.departments.find_one({"_id": ObjectId(str(department_id))})
    except Exception:  # noqa: BLE001
        return None


def _full_name(user, profile):
    if profile and (profile.get("first_name") or profile.get("last_name")):
        return f"{profile.get('first_name', '')} {profile.get('last_name', '')}".strip()
    return (user or {}).get("name") or (user or {}).get("username")


def _category_key(code):
    text = str(code or "").strip().lower()
    mapped = {
        "category_i": "cat1",
        "category_ii": "cat2",
        "category_iii": "cat3",
        "category i": "cat1",
        "category ii": "cat2",
        "category iii": "cat3",
    }.get(text)
    if mapped:
        return mapped
    if text.startswith("cat"):
        return text
    return "cat1"


def qualification_dict(doc):
    return {
        "id": object_id_str(doc["_id"]),
        "faculty_profile_id": object_id_str(doc.get("faculty_profile_id")),
        "user_id": object_id_str(doc.get("user_id")),
        "degree": doc.get("degree"),
        "specialization": doc.get("specialization"),
        "institution": doc.get("institution"),
        "university": doc.get("board_university") or doc.get("institution"),
        "board_university": doc.get("board_university") or doc.get("institution"),
        "year_of_passing": doc.get("year_of_passing"),
        "yearOfPassing": str(doc.get("year_of_passing") or ""),
        "percentage_or_cgpa": doc.get("percentage_or_cgpa"),
        "percentageOrCgpa": doc.get("percentage_or_cgpa"),
        "created_at": iso_datetime(doc.get("created_at")),
        "updated_at": iso_datetime(doc.get("updated_at")),
    }


def experience_dict(doc):
    return {
        "id": object_id_str(doc["_id"]),
        "faculty_profile_id": object_id_str(doc.get("faculty_profile_id")),
        "user_id": object_id_str(doc.get("user_id")),
        "organization": doc.get("organization"),
        "institution": doc.get("organization"),
        "designation": doc.get("designation"),
        "experience_type": doc.get("experience_type"),
        "employmentType": doc.get("employment_type") or doc.get("experience_type"),
        "from_date": iso_date(doc.get("from_date")),
        "startDate": iso_date(doc.get("from_date")),
        "to_date": iso_date(doc.get("to_date")),
        "endDate": iso_date(doc.get("to_date")) or "",
        "is_current": bool(doc.get("is_current")),
        "isCurrent": bool(doc.get("is_current")),
        "description": doc.get("description"),
        "totalExperience": doc.get("description") or "",
        "created_at": iso_datetime(doc.get("created_at")),
        "updated_at": iso_datetime(doc.get("updated_at")),
    }


def profile_dict(profile, user, department=None, qualifications=None, experience=None, db=None):
    db = db if db is not None else get_db()
    qualifications = qualifications or []
    experience = experience or []
    department = department or _dept(db, (user or {}).get("department_id"))
    full_name = _full_name(user, profile)
    personal = {
        "userId": object_id_str((user or {}).get("_id")),
        "fullName": full_name,
        "employeeId": (user or {}).get("employee_id") or (profile or {}).get("employee_id"),
        "email": (user or {}).get("email"),
        "phone": (user or {}).get("phone") or (profile or {}).get("contact_number"),
        "alternateEmail": (profile or {}).get("alternate_email"),
        "department": (department or {}).get("name"),
        "departmentId": object_id_str((user or {}).get("department_id")),
        "designation": (user or {}).get("designation") or (profile or {}).get("designation"),
        "dateOfJoining": iso_date((profile or {}).get("date_of_joining")),
        "dateOfBirth": iso_date((profile or {}).get("date_of_birth")),
        "gender": (profile or {}).get("gender"),
        "bloodGroup": (profile or {}).get("blood_group"),
        "address": (profile or {}).get("address"),
        "researchInterests": (profile or {}).get("research_interests"),
        "teachingInterests": (profile or {}).get("subjects_handled"),
        "subjectsHandled": (profile or {}).get("subjects_handled"),
        "professionalMemberships": (profile or {}).get("professional_memberships"),
        "photograph": (profile or {}).get("photograph"),
        "disciplineGroup": (profile or {}).get("discipline_group") or "science",
        "institutionName": (user or {}).get("institution_name"),
    }
    teaching_years = 0.0
    for exp in experience:
        start = exp.get("from_date")
        end = exp.get("to_date")
        if start:
            import datetime as _dt

            end_date = end.date() if hasattr(end, "date") else end
            start_date = start.date() if hasattr(start, "date") else start
            end_date = end_date or _dt.date.today()
            if end_date >= start_date:
                teaching_years += (end_date - start_date).days / 365.25

    data = {
        "id": object_id_str((profile or {}).get("_id")),
        "user_id": object_id_str((user or {}).get("_id")),
        "employee_id": personal["employeeId"],
        "full_name": full_name,
        "first_name": (profile or {}).get("first_name"),
        "last_name": (profile or {}).get("last_name"),
        "department_id": personal["departmentId"],
        "department_name": personal["department"],
        "designation": personal["designation"],
        "date_of_birth": personal["dateOfBirth"],
        "gender": personal["gender"],
        "blood_group": personal["bloodGroup"],
        "date_of_joining": personal["dateOfJoining"],
        "contact_number": personal["phone"],
        "alternate_email": personal["alternateEmail"],
        "address": personal["address"],
        "research_interests": personal["researchInterests"],
        "professional_memberships": personal["professionalMemberships"],
        "subjects_handled": personal["subjectsHandled"],
        "discipline_group": personal["disciplineGroup"],
        "experience_summary": {
            "total_experience_years": round(teaching_years, 2),
            "teaching_experience_years": round(teaching_years, 2),
        },
        "personalInfo": personal,
        "qualifications": [qualification_dict(item) for item in qualifications],
        "work_experiences": [experience_dict(item) for item in experience],
        "experience": [experience_dict(item) for item in experience],
        "created_at": iso_datetime((profile or {}).get("created_at")),
        "updated_at": iso_datetime((profile or {}).get("updated_at")),
    }
    return data


def activity_dict(activity, db=None, include_documents=True):
    db = db if db is not None else get_db()
    faculty = _user(db, activity.get("faculty_id"))
    profile = db.faculty_profiles.find_one({"user_id": activity.get("faculty_id")})
    department = _dept(db, (faculty or {}).get("department_id"))
    category = None
    if activity.get("category_id"):
        try:
            category = db.activity_categories.find_one(
                {"_id": ObjectId(str(activity["category_id"]))}
            )
        except Exception:  # noqa: BLE001
            category = None
    category = category or db.activity_categories.find_one(
        {"category_code": activity.get("category_code")}
    )
    year = None
    if activity.get("academic_year_id"):
        try:
            year = db.academic_years.find_one(
                {"_id": ObjectId(str(activity["academic_year_id"]))}
            )
        except Exception:  # noqa: BLE001
            year = None
    documents = []
    if include_documents:
        documents = list(db.documents.find({"activity_id": activity["_id"]}))
    document = documents[0] if documents else None
    if not document and activity.get("document_id"):
        try:
            document = db.documents.find_one({"_id": ObjectId(str(activity["document_id"]))})
        except Exception:  # noqa: BLE001
            document = None

    data = activity.get("additional_data") or {}
    payload = {
        "id": object_id_str(activity["_id"]),
        "faculty_id": object_id_str(activity.get("faculty_id")),
        "facultyId": object_id_str(activity.get("faculty_id")),
        "faculty_name": _full_name(faculty, profile),
        "facultyName": _full_name(faculty, profile),
        "employee_id": (faculty or {}).get("employee_id"),
        "employeeId": (faculty or {}).get("employee_id"),
        "department_id": object_id_str((faculty or {}).get("department_id")),
        "department": (department or {}).get("name"),
        "academic_year_id": object_id_str(activity.get("academic_year_id")),
        "academic_year": (year or {}).get("year_label"),
        "academicYear": (year or {}).get("year_label")
        or activity.get("academic_year_label"),
        "category_id": object_id_str(activity.get("category_id")),
        "category_code": (category or {}).get("category_code"),
        "category_name": (category or {}).get("name"),
        "category": activity.get("category_name")
        or (category or {}).get("short_name")
        or (category or {}).get("name"),
        "categoryKey": _category_key(
            (category or {}).get("category_code") or activity.get("category_code")
        ),
        "activity_type": activity.get("activity_type"),
        "activityType": activity.get("activity_type"),
        "title": activity.get("title"),
        "description": activity.get("description"),
        "details": activity.get("description"),
        "activity_date": iso_date(activity.get("activity_date")),
        "activityDate": iso_date(activity.get("activity_date")),
        "duration_or_units": activity.get("duration_or_units", 1),
        "co_author_role": activity.get("co_author_role"),
        "status": activity.get("status", "Draft"),
        "verification_status": activity.get("status", "Draft"),
        "hod_remarks": activity.get("hod_remarks"),
        "remarks": activity.get("hod_remarks") or "",
        "submitted_at": iso_datetime(activity.get("submitted_at")),
        "submissionDate": iso_datetime(activity.get("submitted_at")),
        "verified_at": iso_datetime(activity.get("verified_at")),
        "verifiedBy": activity.get("verified_by_name"),
        "documentId": object_id_str((document or {}).get("_id"))
        or object_id_str(activity.get("document_id")),
        "documentName": (document or {}).get("original_filename")
        or activity.get("document_name"),
        "raw_score": activity.get("raw_score", 0),
        "eligible_score": activity.get("eligible_score", 0),
        "final_score": activity.get("final_score", 0),
        "category_limit_applied": activity.get("category_limit_applied"),
        "score_updated_at": iso_datetime(activity.get("score_updated_at")),
        "documents": [document_dict(item) for item in documents],
        "created_at": iso_datetime(activity.get("created_at")),
        "updated_at": iso_datetime(activity.get("updated_at")),
        "additional_data": data,
    }
    # Category-specific fields are repeated at the top level for the forms.
    for key, value in data.items():
        payload.setdefault(key, value)
    return payload


def document_dict(doc):
    size = doc.get("file_size") or 0
    if size >= 1024 * 1024:
        display = f"{size / (1024 * 1024):.1f} MB"
    elif size >= 1024:
        display = f"{size / 1024:.1f} KB"
    else:
        display = f"{size} B"
    status = str(doc.get("verification_status") or "Pending").title()
    return {
        "id": object_id_str(doc["_id"]),
        "faculty_id": object_id_str(doc.get("faculty_id")),
        "activity_id": object_id_str(doc.get("activity_id")),
        "title": doc.get("title") or doc.get("original_filename"),
        "category": doc.get("category") or "Other Academic Record",
        "document_type": doc.get("category") or "general",
        "fileName": doc.get("original_filename"),
        "original_filename": doc.get("original_filename"),
        "fileSize": display,
        "file_size": size,
        "fileType": doc.get("file_type"),
        "file_type": doc.get("file_type"),
        "uploadDate": iso_date(doc.get("upload_date")),
        "uploadedAt": iso_datetime(doc.get("upload_date")),
        "status": status,
        "verification_status": status,
        "remarks": doc.get("remarks"),
        "verified_at": iso_datetime(doc.get("verified_at")),
        "verified_by": object_id_str(doc.get("verified_by_user_id")),
        "downloadUrl": f"/api/documents/{object_id_str(doc['_id'])}/download",
    }


def department_dict(doc, faculty_count=None, db=None):
    db = db if db is not None else get_db()
    if faculty_count is None:
        faculty_count = db.users.count_documents(
            {"department_id": doc["_id"], "role": "faculty", "is_active": True}
        )
    return {
        "id": object_id_str(doc["_id"]),
        "code": doc.get("code"),
        "name": doc.get("name"),
        "description": doc.get("description"),
        "hod": doc.get("hod_name") or "",
        "hod_name": doc.get("hod_name"),
        "facultyCount": faculty_count,
        "faculty_count": faculty_count,
        "activeStatus": doc.get("active_status", "Active"),
        "status": doc.get("active_status", "Active"),
        "created_at": iso_datetime(doc.get("created_at")),
    }


def year_dict(doc):
    status = doc.get("status")
    if not status:
        status = "Active" if doc.get("is_active") else "Archived"
    return {
        "id": object_id_str(doc["_id"]),
        "year": doc.get("year_label"),
        "year_label": doc.get("year_label"),
        "startDate": iso_date(doc.get("start_date")),
        "endDate": iso_date(doc.get("end_date")),
        "start_date": iso_date(doc.get("start_date")),
        "end_date": iso_date(doc.get("end_date")),
        "submissionDeadline": iso_date(doc.get("submission_deadline")),
        "submission_deadline": iso_date(doc.get("submission_deadline")),
        "status": status,
        "is_active": bool(doc.get("is_active")),
        "is_current": bool(doc.get("is_active")),
        "created_at": iso_datetime(doc.get("created_at")),
    }


def category_dict(doc):
    code = str(doc.get("category_code") or "").upper()
    key = doc.get("category_key") or _category_key(code)
    short = doc.get("short_name") or {
        "CATEGORY_I": "Category I",
        "CATEGORY_II": "Category II",
        "CATEGORY_III": "Category III",
    }.get(code, code)
    return {
        "id": object_id_str(doc["_id"]),
        "key": key,
        "categoryKey": key,
        "category_code": code,
        "name": doc.get("name"),
        "shortName": short,
        "description": doc.get("description"),
        "status": doc.get("status", "Active"),
        "activityTypes": doc.get("activity_types", []),
        "activity_types": doc.get("activity_types", []),
        "maxScore": doc.get("max_score_limit"),
        "max_score_limit": doc.get("max_score_limit"),
        "minScore": doc.get("min_score_required"),
        "min_score_required": doc.get("min_score_required"),
        "created_at": iso_datetime(doc.get("created_at")),
    }


def rule_dict(doc):
    category = {
        "CATEGORY_I": "Category I",
        "CATEGORY_II": "Category II",
        "CATEGORY_III": "Category III",
    }.get(doc.get("category_code"), doc.get("category_code"))
    base = doc.get("base_score")
    unit = doc.get("scoring_unit") or "fixed"
    unit_label = {
        "fixed": "per activity",
        "per_paper": "per paper",
        "per_book": "per book",
        "per_chapter": "per chapter",
        "per_patent": "per patent",
        "per_project": "per project",
        "per_hour": "per hour",
        "per_unit": "per unit",
    }.get(unit, unit)
    max_score = doc.get("max_score_per_activity")
    if max_score is None:
        max_score = base
    if doc.get("score_per_unit"):
        score_per_unit = doc["score_per_unit"]
    elif isinstance(base, (int, float)):
        score_per_unit = f"{base:g} {unit_label}"
    else:
        score_per_unit = unit_label
    return {
        "id": object_id_str(doc["_id"]),
        "ruleCode": doc.get("rule_code"),
        "rule_code": doc.get("rule_code"),
        "category": category,
        "category_code": doc.get("category_code"),
        "subCategory": doc.get("sub_category") or doc.get("activity_type"),
        "sub_category": doc.get("sub_category"),
        "description": doc.get("description"),
        "baseScore": base,
        "base_score": base,
        "maxScore": max_score,
        "max_score_per_activity": doc.get("max_score_per_activity"),
        "scorePerUnit": score_per_unit,
        "ruleVersion": doc.get("rule_version"),
        "rule_version": doc.get("rule_version"),
        "group": doc.get("group"),
        "groupLabel": doc.get("group_label"),
        "variant": doc.get("variant"),
        "activityTypes": doc.get("activity_types", []),
        "frameworkId": doc.get("framework_id"),
        "frameworkName": doc.get("framework_name"),
        "regulationName": doc.get("regulation_name"),
        "regulationYear": doc.get("regulation_year"),
        "amendmentVersion": doc.get("amendment_version"),
        "applicableCadres": doc.get("applicable_cadres", []),
        "applicableDisciplines": doc.get("applicable_disciplines", []),
        "effectiveFrom": doc.get("effective_from"),
        "sourceReference": doc.get("source_reference"),
        "sourceUrl": doc.get("source_url"),
        "verificationStatus": doc.get("verification_status"),
        "requiresEvidence": doc.get("requires_evidence", True),
        "isActive": doc.get("is_active", True),
    }


def audit_dict(doc):
    return {
        "id": object_id_str(doc["_id"]),
        "actor": doc.get("actor_name") or "System",
        "actor_id": object_id_str(doc.get("actor_id")),
        "action": doc.get("action"),
        "target": doc.get("target"),
        "ipAddress": doc.get("ip_address"),
        "timestamp": iso_datetime(doc.get("timestamp")),
        "meta": doc.get("meta", {}),
    }
