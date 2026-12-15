"""Application factory for the MongoDB-backed Faculty Profile Builder API."""
from __future__ import annotations

import os

from bson import ObjectId
from flask import Flask, jsonify, request
from flask_jwt_extended import get_jwt_identity
from werkzeug.exceptions import HTTPException

from app.config import config_by_name
from app.db import get_db, init_mongo
from app.errors import ApiError
from app.extensions import cors, jwt


def create_app(config_name=None):
    if config_name is None:
        config_name = os.getenv("FLASK_ENV", "development")
    config_name = str(config_name).strip().lower()

    app = Flask(__name__)
    config_class = config_by_name.get(config_name, config_by_name["default"])
    app.config.from_object(config_class)
    app.json.sort_keys = False

    if config_name == "production":
        insecure_defaults = {
            "change-this-development-secret-key",
            "change-this-development-jwt-secret-key",
        }

        def _weak_secret(value):
            return not value or value in insecure_defaults or len(str(value)) < 16

        if _weak_secret(app.config["SECRET_KEY"]) or _weak_secret(
            app.config["JWT_SECRET_KEY"]
        ):
            raise RuntimeError(
                "Production requires SECRET_KEY and JWT_SECRET_KEY to be set to "
                "long random values (at least 16 characters)."
            )

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    # MongoDB is the only application database.  Indexes are created here so a
    # fresh database is immediately safe for concurrent requests.
    init_mongo(app)

    jwt.init_app(app)
    origins = app.config.get("CORS_ORIGINS")
    if origins is None:
        origins = ["*"]
    elif isinstance(origins, str):
        origins = [origin.strip() for origin in origins.split(",") if origin.strip()]
    if not origins:
        # Fail closed in production: no cross-origin browser access until the
        # trusted frontend origin(s) are listed in CORS_ORIGINS.
        app.logger.warning(
            "CORS_ORIGINS is empty; cross-origin browser requests will be blocked."
        )
    cors.init_app(
        app,
        resources={r"/api/*": {"origins": origins}},
        allow_headers=["Authorization", "Content-Type", "Accept"],
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        expose_headers=["Content-Disposition"],
    )

    # ------------------------------------------------------------------ JWT
    @jwt.user_lookup_loader
    def user_lookup_callback(_jwt_header, jwt_data):
        identity = jwt_data.get("sub")
        try:
            return get_db().users.find_one({"_id": ObjectId(str(identity))})
        except Exception:  # noqa: BLE001
            return None

    @jwt.token_in_blocklist_loader
    def check_if_token_revoked(_jwt_header, jwt_payload):
        db = get_db()
        jti = jwt_payload.get("jti")
        if jti and db.token_blocklist.find_one({"jti": jti}):
            return True
        try:
            user = db.users.find_one({"_id": ObjectId(str(jwt_payload.get("sub")))})
        except Exception:  # noqa: BLE001
            return True
        return not user or not user.get("is_active", True)

    @jwt.unauthorized_loader
    def unauthorized_callback(_reason):
        return jsonify(
            {
                "success": False,
                "message": "Authentication required. Include a Bearer access token.",
            }
        ), 401

    @jwt.invalid_token_loader
    def invalid_token_callback(_reason):
        return jsonify({"success": False, "message": "Invalid access token."}), 401

    @jwt.expired_token_loader
    def expired_token_callback(_jwt_header, _jwt_payload):
        return jsonify(
            {
                "success": False,
                "message": "Access token has expired. Please log in again.",
            }
        ), 401

    @jwt.revoked_token_loader
    def revoked_token_callback(_jwt_header, _jwt_payload):
        return jsonify(
            {
                "success": False,
                "message": "Access token has been revoked. Please log in again.",
            }
        ), 401

    # --------------------------------------------------------------- errors
    @app.errorhandler(ApiError)
    def handle_api_error(error):
        return jsonify(error.to_dict()), error.status_code

    @app.errorhandler(400)
    def bad_request(_error):
        return jsonify({"success": False, "message": "Bad request."}), 400

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify({"success": False, "message": "Resource not found."}), 404

    @app.errorhandler(405)
    def method_not_allowed(_error):
        return jsonify(
            {"success": False, "message": "HTTP method not allowed for this endpoint."}
        ), 405

    @app.errorhandler(413)
    def request_entity_too_large(_error):
        max_mb = app.config.get("MAX_CONTENT_LENGTH", 16 * 1024 * 1024) // (1024 * 1024)
        return jsonify(
            {
                "success": False,
                "message": f"File exceeds the maximum size of {max_mb} MB.",
            }
        ), 413

    @app.errorhandler(415)
    def unsupported_media_type(_error):
        return jsonify(
            {
                "success": False,
                "message": "Unsupported media type. JSON or multipart/form-data is required.",
            }
        ), 415

    @app.errorhandler(HTTPException)
    def handle_http_exception(error):
        return jsonify(
            {"success": False, "message": error.description or "HTTP error."}
        ), error.code

    @app.errorhandler(Exception)
    def handle_unexpected_exception(error):
        app.logger.exception("Unhandled application error on %s", request.path)
        return jsonify(
            {"success": False, "message": "An internal server error occurred."}
        ), 500

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        return response

    # ----------------------------------------------------------- blueprints
    from app.cli import register_cli

    register_cli(app)

    from app.routes import (
        activities_bp,
        admin_bp,
        auth_bp,
        documents_bp,
        faculty_bp,
        health_bp,
        hod_bp,
        notifications_bp,
        reference_bp,
        reports_bp,
        scores_bp,
    )

    app.register_blueprint(auth_bp)
    app.register_blueprint(health_bp)
    app.register_blueprint(faculty_bp)
    app.register_blueprint(activities_bp)
    app.register_blueprint(documents_bp)
    app.register_blueprint(scores_bp)
    app.register_blueprint(hod_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(reference_bp)

    @app.get("/")
    def root():
        return jsonify(
            {
                "success": True,
                "system": app.config.get("APP_NAME"),
                "version": "2.0.0",
                "database": "mongodb",
                "status": "operational",
                "documentation": "/api/docs",
            }
        ), 200

    @app.get("/api/docs")
    def api_documentation():
        endpoints = []
        for rule in sorted(app.url_map.iter_rules(), key=lambda item: item.rule):
            if rule.endpoint == "static" or rule.rule.startswith("/static"):
                continue
            methods = sorted(
                method for method in rule.methods if method not in {"HEAD", "OPTIONS"}
            )
            endpoints.append({"path": rule.rule, "methods": methods})
        return jsonify(
            {
                "success": True,
                "authentication": "JWT Bearer token in the Authorization header.",
                "endpoints": endpoints,
                "readme": "README.md",
            }
        ), 200

    # -------------------------------------------------------------- seeding
    if app.config.get("AUTO_SEED"):
        try:
            from seed import seed_database

            seed_database(app=app, demo=True, quiet=True)
        except Exception:  # noqa: BLE001
            app.logger.exception("Automatic development seed failed")

    return app
