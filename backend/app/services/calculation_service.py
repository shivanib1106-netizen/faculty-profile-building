"""Persistence and presentation layer for UGC score calculations."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from bson import ObjectId
from flask import current_app

from app.db import get_db
from app.services.ugc_calculator import calculate_research_score
from app.services.ugc_rules import FRAMEWORK_ID, RULE_VERSION, seed_ugc_rules
from app.utils.helpers import now_utc, object_id_str, serialize


def _decimal(value):
    return Decimal(str(value or 0))


def get_settings(db=None):
    db = db if db is not None else get_db()
    settings = db.system_settings.find_one({"_id": "global"}) or {}
    settings.setdefault("institution_name", "College of Engineering & Technology")
    settings.setdefault("support_email", "api-cell@college.edu")
    settings.setdefault("allow_self_registration", True)
    settings.setdefault("require_hod_remarks_on_rejection", True)
    settings.setdefault("max_upload_size_mb", 10)
    settings.setdefault("allowed_file_types", ["pdf", "jpg", "jpeg", "png"])
    settings.setdefault("active_framework_id", FRAMEWORK_ID)
    settings.setdefault("active_profile_id", "institutional-review")
    settings.setdefault("scoring_rule_version", RULE_VERSION)
    return settings


def get_framework(framework_id=None, db=None):
    db = db if db is not None else get_db()
    framework_id = framework_id or get_settings(db).get("active_framework_id") or FRAMEWORK_ID
    framework = db.frameworks.find_one({"framework_id": framework_id})
    if not framework and framework_id == FRAMEWORK_ID:
        framework = seed_ugc_rules(db)
    return framework


def get_rule_index(db=None, framework_id=None):
    db = db if db is not None else get_db()
    framework_id = framework_id or FRAMEWORK_ID
    rules = db.scoring_rules.find(
        {"framework_id": framework_id, "is_active": {"$ne": False}}
    )
    return {rule["rule_code"]: rule for rule in rules}


def _resolve_year(db, academic_year):
    if academic_year in (None, ""):
        return db.academic_years.find_one({"is_active": True}) or db.academic_years.find_one(
            sort=[("start_date", -1)]
        )
    try:
        oid = ObjectId(str(academic_year))
        found = db.academic_years.find_one({"_id": oid})
        if found:
            return found
    except Exception:  # noqa: BLE001
        pass
    return db.academic_years.find_one({"year_label": str(academic_year)})


def calculate_for_faculty(
    faculty_id,
    academic_year,
    *,
    calculation_type="VERIFIED_ONLY",
    user_id=None,
    save_history=False,
    framework_id=None,
    profile_id=None,
    discipline_group=None,
):
    db = get_db()
    faculty = db.users.find_one({"_id": ObjectId(str(faculty_id))})
    if not faculty:
        raise ValueError("Faculty user not found.")
    year = _resolve_year(db, academic_year)
    if not year:
        raise ValueError("Academic year not found.")

    framework = get_framework(framework_id, db)
    if not framework:
        raise ValueError("Scoring framework not found.")
    settings = get_settings(db)
    profile_id = profile_id or settings.get("active_profile_id") or "institutional-review"

    profile = db.faculty_profiles.find_one({"user_id": faculty["_id"]}) or {}
    discipline = (
        discipline_group
        or profile.get("discipline_group")
        or faculty.get("discipline_group")
        or "science"
    )

    activities = list(
        db.activities.find(
            {"faculty_id": faculty["_id"], "academic_year_id": year["_id"]}
        ).sort([("activity_date", 1), ("_id", 1)])
    )
    documents = []
    doc_ids = [a.get("document_id") for a in activities if a.get("document_id")]
    if doc_ids:
        documents = list(db.documents.find({"_id": {"$in": doc_ids}}))
    categories = list(db.activity_categories.find({}).sort([("category_code", 1)]))
    rules = get_rule_index(db, framework.get("framework_id"))

    result = calculate_research_score(
        activities,
        rules,
        categories=categories,
        discipline_group=discipline,
        calculation_type=calculation_type,
        framework=framework,
        profile_id=profile_id,
        documents=documents,
        require_verified_evidence=current_app.config.get("REQUIRE_VERIFIED_EVIDENCE", True),
    )
    result.update(
        {
            "faculty_id": object_id_str(faculty["_id"]),
            "faculty_name": faculty.get("name") or faculty.get("username"),
            "employee_id": faculty.get("employee_id"),
            "department_id": object_id_str(faculty.get("department_id")),
            "academic_year_id": object_id_str(year["_id"]),
            "academic_year": year.get("year_label"),
            "profile_id": profile_id,
            "calculation_date": now_utc().isoformat() + "Z",
        }
    )

    if save_history:
        history = _persist(
            db,
            result,
            faculty=faculty,
            year=year,
            activities=activities,
            calculation_type=calculation_type,
            user_id=user_id,
            framework=framework,
            discipline=discipline,
        )
        result["calculation_history_id"] = object_id_str(history["_id"])
        result["persisted"] = True
        result["status"] = history["status"]
    else:
        result["calculation_history_id"] = None
        result["persisted"] = False
        result["status"] = "OFFICIAL" if calculation_type == "VERIFIED_ONLY" else "PROVISIONAL"
    return result


def _persist(db, result, *, faculty, year, activities, calculation_type, user_id, framework, discipline):
    now = now_utc()
    status = "OFFICIAL" if calculation_type == "VERIFIED_ONLY" else "PROVISIONAL"
    if status == "OFFICIAL":
        db.api_calculations.update_many(
            {
                "faculty_id": faculty["_id"],
                "academic_year_id": year["_id"],
                "status": "OFFICIAL",
            },
            {"$set": {"status": "SUPERSEDED", "superseded_at": now}},
        )

    doc = {
        "faculty_id": faculty["_id"],
        "academic_year_id": year["_id"],
        "academic_year_label": year.get("year_label"),
        "framework_id": result.get("framework_id"),
        "framework_name": result.get("framework_name"),
        "rule_version": result.get("rule_version"),
        "rule_versions": result.get("rule_versions", []),
        "profile_id": result.get("profile_id"),
        "discipline_group": discipline,
        "categories": serialize(result.get("categories", [])),
        "total_raw_score": result.get("total_raw_score", 0),
        "total_eligible_score": result.get("total_eligible_score", 0),
        "total_final_score": result.get("total_final_score", 0),
        "combined_cap_applied": result.get("combined_cap_applied", False),
        "combined_cap_group_score": result.get("combined_cap_group_score", 0),
        "research_paper_count": result.get("research_paper_count", 0),
        "categories_with_score": result.get("categories_with_score", 0),
        "activities_breakdown": serialize(result.get("activities_breakdown", [])),
        "eligibility": serialize(result.get("eligibility", {})),
        "missing_information": result.get("missing_information", []),
        "warnings": result.get("warnings", []),
        "scoring_notes": result.get("scoring_notes", []),
        "source_reference": result.get("source_reference"),
        "calculation_type": calculation_type,
        "status": status,
        "calculated_by_user_id": ObjectId(str(user_id)) if user_id else faculty["_id"],
        "calculation_date": now,
        "superseded_at": None,
    }
    inserted = db.api_calculations.insert_one(doc)
    doc["_id"] = inserted.inserted_id

    # Keep a lightweight snapshot on each activity for quick list rendering.
    scores = {str(item["activity_id"]): item for item in result.get("activities_breakdown", [])}
    for activity in activities:
        item = scores.get(str(activity["_id"]))
        db.activities.update_one(
            {"_id": activity["_id"]},
            {
                "$set": {
                    "raw_score": item.get("raw_score", 0) if item else 0,
                    "eligible_score": item.get("eligible_score", 0) if item else 0,
                    "final_score": item.get("final_score", 0) if item else 0,
                    "category_limit_applied": None,
                    "score_updated_at": now,
                }
            },
        )
    return doc


def get_latest_official(faculty_id, academic_year_id=None, db=None):
    db = db if db is not None else get_db()
    query = {"faculty_id": ObjectId(str(faculty_id)), "status": "OFFICIAL"}
    if academic_year_id:
        query["academic_year_id"] = ObjectId(str(academic_year_id))
    return db.api_calculations.find_one(query, sort=[("calculation_date", -1)])


def list_history(faculty_id, academic_year=None, db=None, limit=50):
    db = db if db is not None else get_db()
    query = {"faculty_id": ObjectId(str(faculty_id))}
    if academic_year:
        year = _resolve_year(db, academic_year)
        if year:
            query["academic_year_id"] = year["_id"]
    return list(
        db.api_calculations.find(query)
        .sort([("calculation_date", -1)])
        .limit(min(200, int(limit or 50)))
    )


def get_calculation(calculation_id, faculty_id=None, db=None):
    db = db if db is not None else get_db()
    query = {"_id": ObjectId(str(calculation_id))}
    if faculty_id:
        query["faculty_id"] = ObjectId(str(faculty_id))
    return db.api_calculations.find_one(query)


def frontend_score_object(result, year_label, activities=None):
    """Convert an engine result into the shape consumed by the React client."""
    activities = activities or []
    category_by_code = {cat.get("category_code"): cat for cat in result.get("categories", [])}
    key_map = {
        "CATEGORY_I": ("cat1", "Category I - Teaching, Learning and Evaluation"),
        "CATEGORY_II": (
            "cat2",
            "Category II - Co-curricular, Extension and Professional Development",
        ),
        "CATEGORY_III": ("cat3", "Category III - Research and Academic Contributions"),
    }
    categories = []
    for code, (key, title) in key_map.items():
        cat = category_by_code.get(code) or {}
        breakdown = []
        for item in cat.get("items", []):
            breakdown.append(
                {
                    "item": item.get("title"),
                    "claimed": item.get("raw_score", 0),
                    "approved": item.get("final_score", 0),
                    "rule": item.get("rule_code"),
                    "source": item.get("source_reference"),
                    "status": item.get("status"),
                    "warnings": item.get("warnings", []),
                }
            )
        categories.append(
            {
                "key": key,
                "title": title,
                "totalActivities": cat.get("activity_count", 0),
                "approvedActivities": cat.get("approved_count", 0),
                "rawScore": cat.get("raw_score", 0),
                "eligibleScore": cat.get("eligible_score", 0),
                "applicableCap": cat.get("cap_applied"),
                "finalScore": cat.get("final_score", 0),
                "status": "Verified"
                if result.get("calculation_type") == "VERIFIED_ONLY"
                else "Provisional",
                "breakdown": breakdown,
            }
        )

    is_official = result.get("calculation_type") == "VERIFIED_ONLY"
    caps = [cat.get("cap_applied") for cat in result.get("categories", []) if cat.get("cap_applied") is not None]
    return {
        "academicYear": year_label or result.get("academic_year"),
        "calculationDate": (result.get("calculation_date") or "")[:10],
        "verificationStatus": "Verified" if is_official else "Provisional",
        "frameworkId": result.get("framework_id"),
        "frameworkName": result.get("framework_name"),
        "ruleVersion": result.get("rule_version"),
        "profileId": result.get("profile_id"),
        "overallScore": {
            "totalClaimed": result.get("total_raw_score", 0),
            "totalApproved": result.get("total_eligible_score", 0),
            "applicableCap": sum(caps) if caps else None,
            "finalAccepted": result.get("total_final_score", 0),
        },
        "eligibility": result.get("eligibility"),
        "researchPaperCount": result.get("research_paper_count"),
        "categoriesWithScore": result.get("categories_with_score"),
        "combinedCapApplied": result.get("combined_cap_applied"),
        "warnings": result.get("warnings", []),
        "missingInformation": result.get("missing_information", []),
        "scoringNotes": result.get("scoring_notes", []),
        "sourceReference": result.get("source_reference"),
        "calculationHistoryId": result.get("calculation_history_id"),
        "categories": categories,
    }


def score_from_persisted(doc, year_label=None):
    result = dict(doc)
    result["calculation_date"] = (
        doc["calculation_date"].isoformat() + "Z"
        if isinstance(doc.get("calculation_date"), datetime)
        else doc.get("calculation_date")
    )
    result["categories"] = [
        {
            **cat,
            "items": [
                item
                for item in doc.get("activities_breakdown", [])
                if item.get("category_code") == cat.get("category_code")
            ],
        }
        for cat in doc.get("categories", [])
    ]
    result["calculation_type"] = doc.get("calculation_type", "VERIFIED_ONLY")
    return frontend_score_object(result, year_label or doc.get("academic_year_label"))


def dashboard_score(faculty_id, academic_year_id=None, db=None):
    """Latest official calculation, else a provisional preview, else None."""
    db = db if db is not None else get_db()
    latest = get_latest_official(faculty_id, academic_year_id, db)
    if latest:
        return score_from_persisted(latest, latest.get("academic_year_label"))
    try:
        result = calculate_for_faculty(
            faculty_id,
            academic_year_id,
            calculation_type="ALL_ACTIVITIES",
            user_id=faculty_id,
            save_history=False,
        )
    except Exception:  # noqa: BLE001
        return None
    has_activity = bool(result.get("activities_breakdown"))
    if not has_activity and not result.get("total_raw_score"):
        return None
    return frontend_score_object(result, result.get("academic_year"))
