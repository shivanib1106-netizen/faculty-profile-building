"""Pytest fixtures.

Tests prefer the local MongoDB instance and fall back to mongomock when it is
not reachable.  Set ``MONGO_MOCK=1`` to force mongomock.
"""
from __future__ import annotations

import os
import shutil

import pytest

os.environ.setdefault("FLASK_ENV", "testing")


def _mongo_available():
    if os.environ.get("MONGO_MOCK", "").strip().lower() in {"1", "true", "yes", "on"}:
        return False
    try:
        from pymongo import MongoClient

        client = MongoClient(
            os.environ.get("MONGODB_URI", "mongodb://127.0.0.1:27017"),
            serverSelectionTimeoutMS=800,
        )
        client.admin.command("ping")
        client.close()
        return True
    except Exception:  # noqa: BLE001
        return False


MONGO_AVAILABLE = _mongo_available()
if not MONGO_AVAILABLE:
    os.environ["MONGO_MOCK"] = "1"

from app import create_app  # noqa: E402
from app.db import ensure_indexes  # noqa: E402
from seed import seed_database  # noqa: E402


@pytest.fixture()
def app():
    application = create_app("testing")
    with application.app_context():
        db = application.extensions["mongo_db"]
        if MONGO_AVAILABLE:
            application.extensions["mongo_client"].drop_database(db.name)
            ensure_indexes(db)
        else:
            for name in db.list_collection_names():
                db[name].delete_many({})
        seed_database(app=application, demo=True, quiet=True)
    yield application
    upload_folder = application.config["UPLOAD_FOLDER"]
    if os.path.isdir(upload_folder):
        shutil.rmtree(upload_folder, ignore_errors=True)


@pytest.fixture()
def client(app):
    return app.test_client()


def login(client, email, password="Demo@123"):
    response = client.post(
        "/api/auth/login", json={"identifier": email, "password": password}
    )
    assert response.status_code == 200, response.get_json()
    return response.get_json()["token"]


def headers(client, email, password="Demo@123"):
    return {"Authorization": f"Bearer {login(client, email, password)}"}


@pytest.fixture()
def faculty_headers(client):
    return headers(client, "faculty@college.edu")


@pytest.fixture()
def hod_headers(client):
    return headers(client, "hod@college.edu")


@pytest.fixture()
def admin_headers(client):
    return headers(client, "admin@college.edu")


@pytest.fixture()
def year_label(client, faculty_headers):
    response = client.get("/api/academic-years", headers=faculty_headers)
    years = response.get_json()
    active = next((item for item in years if item.get("is_active")), years[0])
    return active["year"]
