"""Secure evidence file storage."""
from __future__ import annotations

import hashlib
import os
import uuid
from datetime import datetime

from flask import current_app
from werkzeug.utils import secure_filename

from app.errors import ValidationError

MAGIC_SIGNATURES = {
    b"%PDF": "application/pdf",
    b"\xff\xd8\xff": "image/jpeg",
    b"\x89PNG\r\n\x1a\n": "image/png",
}


def _allowed_extension(filename, allowed):
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in allowed


def _sniff_mime(head):
    for signature, mime in MAGIC_SIGNATURES.items():
        if head.startswith(signature):
            return mime
    return None


def save_evidence(file_storage, faculty_id):
    if not file_storage or not file_storage.filename:
        raise ValidationError("A supporting file is required.")
    original = secure_filename(file_storage.filename)
    if not original:
        raise ValidationError("The uploaded file name is invalid.")
    allowed = current_app.config.get("ALLOWED_EXTENSIONS", {"pdf", "jpg", "jpeg", "png"})
    if not _allowed_extension(original, allowed):
        raise ValidationError(
            "Unsupported file type. Allowed types: " + ", ".join(sorted(allowed)) + "."
        )

    head = file_storage.stream.read(16)
    file_storage.stream.seek(0)
    mime = _sniff_mime(head)
    if mime is None or mime not in current_app.config.get("ALLOWED_MIME_TYPES", set()):
        raise ValidationError(
            "The file content does not match an allowed PDF, JPG or PNG document."
        )

    max_bytes = current_app.config.get("MAX_CONTENT_LENGTH", 16 * 1024 * 1024)
    file_storage.stream.seek(0, os.SEEK_END)
    size = file_storage.stream.tell()
    file_storage.stream.seek(0)
    if size <= 0:
        raise ValidationError("The uploaded file is empty.")
    if size > max_bytes:
        raise ValidationError(
            f"The file exceeds the maximum size of {max_bytes // (1024 * 1024)} MB."
        )

    folder = os.path.join(current_app.config["UPLOAD_FOLDER"], str(faculty_id))
    os.makedirs(folder, exist_ok=True)
    extension = original.rsplit(".", 1)[1].lower()
    stored_filename = f"{uuid.uuid4().hex}.{extension}"
    path = os.path.join(folder, stored_filename)
    file_storage.save(path)

    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)

    return {
        "original_filename": original,
        "stored_filename": stored_filename,
        "file_path": path,
        "file_type": mime,
        "file_size": size,
        "checksum_sha256": digest.hexdigest(),
    }


def resolve_path(file_path):
    if not file_path:
        return None
    root = os.path.abspath(current_app.config["UPLOAD_FOLDER"])
    candidate = os.path.abspath(file_path)
    if not candidate.startswith(root + os.sep) and candidate != root:
        return None
    return candidate if os.path.isfile(candidate) else None


def delete_file(file_path):
    path = resolve_path(file_path)
    if path:
        try:
            os.remove(path)
        except OSError:
            pass
