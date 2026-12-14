"""Shared JSON request/response helpers."""
from __future__ import annotations

from bson import ObjectId
from flask import jsonify, request

from app.errors import ValidationError


def json_body():
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ValidationError("The request body must be a JSON object.")
    return data


def success(data=None, message=None, status=200):
    payload = {"success": True}
    if message:
        payload["message"] = message
    if data is not None:
        payload["data"] = data
    return jsonify(payload), status


def identity_object_id():
    from flask_jwt_extended import get_jwt_identity

    try:
        return ObjectId(str(get_jwt_identity()))
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("The authenticated user identity is invalid.") from exc


def bool_arg(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}
