"""Unauthenticated liveness and readiness endpoints.

``GET /health`` is intentionally independent of MongoDB so uptime monitors can
tell that the Flask process is running even when the database is unavailable.
``GET /health/ready`` performs the database ping and returns HTTP 503 when
MongoDB cannot be reached.

Neither endpoint requires authentication and neither exposes connection
strings, credentials, hostnames or the database name.
"""
from flask import Blueprint, current_app, jsonify

health_bp = Blueprint("health", __name__)

SERVICE_NAME = "Faculty Profile Builder API"


def _no_store(payload, status_code):
    response = jsonify(payload)
    response.status_code = status_code
    # Monitoring services must always receive the live status, never a cached one.
    response.headers["Cache-Control"] = "no-store"
    return response


@health_bp.get("/health")
def health():
    """Lightweight liveness check suitable for UptimeRobot HTTP(s) monitoring."""
    return _no_store({"status": "healthy", "service": SERVICE_NAME}, 200)


@health_bp.get("/health/ready")
def readiness():
    """Database readiness check, kept separate from the basic liveness probe."""
    try:
        current_app.extensions["mongo_client"].admin.command("ping")
    except Exception:  # noqa: BLE001
        current_app.logger.warning("MongoDB readiness check failed", exc_info=True)
        return _no_store({"status": "not_ready", "database": "disconnected"}, 503)
    return _no_store({"status": "ready", "database": "connected"}, 200)
