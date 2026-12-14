"""MongoDB connection, index management and transaction-free helpers."""
from __future__ import annotations

from pymongo import ASCENDING, DESCENDING, MongoClient

from app.config import basedir  # noqa: F401  (keeps .env loading deterministic)

_client = None


def init_mongo(app):
    """Create the MongoClient for this application and register indexes."""
    global _client
    if app.config.get("TESTING") and app.config.get("USE_MONGOMOCK"):
        import mongomock

        _client = mongomock.MongoClient()
    else:
        _client = MongoClient(
            app.config["MONGODB_URI"],
            serverSelectionTimeoutMS=app.config.get("MONGODB_CONNECT_TIMEOUT_MS", 5000),
            tz_aware=False,
        )
    database = _client[app.config["MONGODB_DB"]]
    app.extensions["mongo_client"] = _client
    app.extensions["mongo_db"] = database
    ensure_indexes(database)
    return database


def get_db():
    from flask import current_app

    return current_app.extensions["mongo_db"]


def ensure_indexes(db):
    """Idempotent index creation.  Called at startup and by the test fixture."""
    db.users.create_index([("email", ASCENDING)], unique=True, name="uq_users_email")
    db.users.create_index(
        [("employee_id", ASCENDING)], unique=True, sparse=True, name="uq_users_employee"
    )
    db.users.create_index([("role", ASCENDING), ("department_id", ASCENDING)])
    db.users.create_index([("is_active", ASCENDING)])

    db.faculty_profiles.create_index(
        [("user_id", ASCENDING)], unique=True, name="uq_profile_user"
    )
    db.faculty_profiles.create_index(
        [("employee_id", ASCENDING)], unique=True, name="uq_profile_employee"
    )
    db.faculty_profiles.create_index([("department_id", ASCENDING)])

    db.qualifications.create_index([("user_id", ASCENDING)])
    db.teaching_experience.create_index([("user_id", ASCENDING)])

    db.activities.create_index(
        [("faculty_id", ASCENDING), ("academic_year_id", ASCENDING)],
        name="ix_activity_faculty_year",
    )
    db.activities.create_index(
        [("status", ASCENDING), ("academic_year_id", ASCENDING)],
        name="ix_activity_status_year",
    )
    db.activities.create_index([("department_id", ASCENDING), ("status", ASCENDING)])
    db.activities.create_index([("activity_date", ASCENDING)])

    db.documents.create_index([("faculty_id", ASCENDING), ("upload_date", DESCENDING)])
    db.documents.create_index([("activity_id", ASCENDING)])
    db.documents.create_index([("verification_status", ASCENDING)])

    db.api_calculations.create_index(
        [("faculty_id", ASCENDING), ("academic_year_id", ASCENDING), ("status", ASCENDING)]
    )
    db.api_calculations.create_index([("calculation_date", DESCENDING)])

    db.notifications.create_index(
        [("user_id", ASCENDING), ("is_read", ASCENDING), ("created_at", DESCENDING)]
    )
    db.audit_logs.create_index([("timestamp", DESCENDING)])
    db.audit_logs.create_index([("actor_id", ASCENDING)])

    db.departments.create_index([("code", ASCENDING)], unique=True)
    db.departments.create_index([("name", ASCENDING)], unique=True)
    db.academic_years.create_index([("year_label", ASCENDING)], unique=True)
    db.academic_years.create_index([("is_active", ASCENDING)])
    db.activity_categories.create_index([("category_code", ASCENDING)], unique=True)
    db.scoring_rules.create_index([("rule_code", ASCENDING)], unique=True)
    db.scoring_rules.create_index(
        [("framework_id", ASCENDING), ("category_code", ASCENDING), ("activity_type", ASCENDING)]
    )
    db.frameworks.create_index([("framework_id", ASCENDING)], unique=True)

    db.token_blocklist.create_index([("created_at", ASCENDING)])
    db.password_reset_tokens.create_index(
        [("expires_at", ASCENDING)], expireAfterSeconds=0
    )
    db.password_reset_tokens.create_index([("token_hash", ASCENDING)], unique=True)

    # A single settings document makes the admin settings screen atomic.
    db.system_settings.create_index([("_id", ASCENDING)])
