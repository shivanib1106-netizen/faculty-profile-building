"""Tests for production-safe operational CLI commands."""
from __future__ import annotations

from app.db import get_db


def test_create_admin_command_creates_active_administrator(app):
    runner = app.test_cli_runner()
    result = runner.invoke(
        args=[
            "create-admin",
            "--email",
            "ops-admin@college.edu",
            "--name",
            "Operations Admin",
            "--password",
            "StrongPass@123",
        ]
    )
    assert result.exit_code == 0, result.output

    with app.app_context():
        user = get_db().users.find_one({"email": "ops-admin@college.edu"})

    assert user is not None
    assert user["role"] == "admin"
    assert user["is_active"] is True
    assert user["employee_id"].startswith("ADM")
    assert user["password_hash"] != "StrongPass@123"
    assert "password" not in user


def test_create_admin_command_rejects_duplicate_email(app):
    runner = app.test_cli_runner()
    args = [
        "create-admin",
        "--email",
        "duplicate-admin@college.edu",
        "--name",
        "First Admin",
        "--password",
        "StrongPass@123",
    ]
    assert runner.invoke(args=args).exit_code == 0
    result = runner.invoke(args=args)

    assert result.exit_code != 0
    assert "already exists" in result.output
