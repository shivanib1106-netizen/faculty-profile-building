"""Blueprint registry."""
from app.routes.activity_routes import activities_bp
from app.routes.admin_routes import admin_bp
from app.routes.auth_routes import auth_bp
from app.routes.document_routes import documents_bp
from app.routes.faculty_routes import faculty_bp
from app.routes.health_routes import health_bp
from app.routes.hod_routes import hod_bp
from app.routes.notification_routes import notifications_bp
from app.routes.reference_routes import reference_bp
from app.routes.report_routes import reports_bp
from app.routes.score_routes import scores_bp

__all__ = [
    "activities_bp",
    "admin_bp",
    "auth_bp",
    "documents_bp",
    "faculty_bp",
    "health_bp",
    "hod_bp",
    "notifications_bp",
    "reference_bp",
    "reports_bp",
    "scores_bp",
]
