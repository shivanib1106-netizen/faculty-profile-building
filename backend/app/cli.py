"""Operational CLI commands.

Registered on every application (development, production and WSGI) so a fresh
production deployment can create its first administrator without enabling
demo accounts.
"""
from __future__ import annotations

import secrets

import click
from flask.cli import with_appcontext
from werkzeug.security import generate_password_hash

from app.db import get_db
from app.utils.helpers import EMAIL, now_utc


def register_cli(app):
    @app.cli.command("create-admin")
    @click.option("--email", prompt="Administrator email")
    @click.option("--name", prompt="Full name")
    @click.option(
        "--password",
        prompt=True,
        hide_input=True,
        confirmation_prompt=True,
        help="At least PASSWORD_MIN_LENGTH characters. You are prompted if omitted.",
    )
    @with_appcontext
    def create_admin_command(email, name, password):
        """Create an active administrator account (for initial production setup)."""
        email = email.strip().lower()
        name = name.strip()
        if not EMAIL.match(email):
            raise click.ClickException("Enter a valid email address.")
        if not name:
            raise click.ClickException("Name cannot be empty.")
        min_length = int(app.config.get("PASSWORD_MIN_LENGTH", 8))
        if len(password) < min_length:
            raise click.ClickException(
                f"Password must be at least {min_length} characters long."
            )

        db = get_db()
        if db.users.find_one({"email": email}):
            raise click.ClickException(f"A user with email {email} already exists.")

        now = now_utc()
        db.users.insert_one(
            {
                "name": name,
                "username": email.split("@", 1)[0],
                "employee_id": f"ADM{secrets.token_hex(3).upper()}",
                "email": email,
                "phone": "",
                "role": "admin",
                "department_id": None,
                "designation": "System Administrator",
                "password_hash": generate_password_hash(password),
                "is_active": True,
                "institution_name": "College of Engineering & Technology",
                "created_at": now,
                "updated_at": now,
            }
        )
        click.echo(f"Administrator account created for {email}.")
