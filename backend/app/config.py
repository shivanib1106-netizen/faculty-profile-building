"""Application configuration.

All secrets and infrastructure settings are supplied through environment
variables.  MongoDB is the only supported application database.
"""
import os
from datetime import timedelta

from dotenv import load_dotenv

basedir = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
load_dotenv(os.path.join(basedir, ".env"))


def _env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name, default):
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "change-this-development-secret-key")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "change-this-development-jwt-secret-key")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(
        seconds=_env_int("JWT_ACCESS_TOKEN_EXPIRES", 86400)
    )
    JWT_ERROR_MESSAGE_KEY = "message"

    # MongoDB is the only supported database.
    MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://127.0.0.1:27017")
    MONGODB_DB = os.getenv("MONGODB_DB", "faculty_profile_builder")
    MONGODB_CONNECT_TIMEOUT_MS = _env_int("MONGODB_CONNECT_TIMEOUT_MS", 5000)

    # File upload settings.  Only evidence documents are accepted.
    UPLOAD_FOLDER = os.path.abspath(
        os.getenv("UPLOAD_FOLDER", os.path.join(basedir, "uploads"))
    )
    MAX_CONTENT_LENGTH = _env_int("MAX_CONTENT_LENGTH", 16 * 1024 * 1024)
    ALLOWED_EXTENSIONS = {
        item.strip().lower()
        for item in os.getenv("ALLOWED_EXTENSIONS", "pdf,png,jpg,jpeg").split(",")
        if item.strip()
    }
    ALLOWED_MIME_TYPES = {
        "application/pdf",
        "image/jpeg",
        "image/png",
    }

    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "*").split(",")
        if origin.strip()
    ]

    PASSWORD_MIN_LENGTH = _env_int("PASSWORD_MIN_LENGTH", 8)
    PASSWORD_RESET_TOKEN_MINUTES = _env_int("PASSWORD_RESET_TOKEN_MINUTES", 30)
    FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")

    # When true, an official (VERIFIED_ONLY) calculation requires the linked
    # supporting document to be verified by an administrator/HOD.
    REQUIRE_VERIFIED_EVIDENCE = _env_bool("REQUIRE_VERIFIED_EVIDENCE", True)
    REQUIRE_ACTIVITY_DOCUMENT_FOR_SUBMISSION = _env_bool(
        "REQUIRE_ACTIVITY_DOCUMENT_FOR_SUBMISSION", False
    )
    # Development convenience: create reference data and demo accounts the first
    # time an empty development database is opened.
    AUTO_SEED = _env_bool("AUTO_SEED", True)

    APP_NAME = "Faculty Profile Builder with Automated API Calculation System"


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    DEBUG = False
    AUTO_SEED = False
    MONGODB_DB = os.getenv("MONGODB_TEST_DB", "faculty_profile_builder_test")
    USE_MONGOMOCK = _env_bool("MONGO_MOCK", False)
    UPLOAD_FOLDER = os.path.join(basedir, "tests", "test_uploads")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(seconds=3600)
    REQUIRE_VERIFIED_EVIDENCE = False
    REQUIRE_ACTIVITY_DOCUMENT_FOR_SUBMISSION = False


class ProductionConfig(Config):
    DEBUG = False
    TESTING = False
    # Never create demo accounts or seed reference data automatically in production.
    AUTO_SEED = False
    # Fail closed: only origins explicitly listed in CORS_ORIGINS may call the API.
    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "").split(",")
        if origin.strip()
    ]


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
