"""Production WSGI entry point for gunicorn.

Local development keeps using ``python run.py``. Production servers should run
``gunicorn wsgi:app`` (see ``Procfile``) so the production configuration is the
default even if ``FLASK_ENV`` is not set.
"""
import os

from app import create_app

app = create_app(os.getenv("FLASK_ENV", "production"))
