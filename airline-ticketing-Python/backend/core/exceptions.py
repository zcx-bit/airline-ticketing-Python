"""Centralized exception handling.

DRF will call `exception_handler` configured in settings.
We wrap errors into the same {success,message,content} envelope.
"""

from __future__ import annotations

from typing import Any, Dict

from rest_framework.views import exception_handler as drf_exception_handler
from rest_framework.response import Response


def exception_handler(exc: Exception, context: Dict[str, Any]) -> Response:
    resp = drf_exception_handler(exc, context)
    if resp is None:
        # Unhandled exception -> 500
        return Response(
            {"success": False, "message": "Internal server error", "content": None},
            status=500,
        )

    # DRF errors are usually under resp.data (dict/list). Convert to a human-readable string.
    message = _stringify_error(resp.data)
    return Response(
        {"success": False, "message": message, "content": resp.data},
        status=resp.status_code,
    )


def _stringify_error(data: Any) -> str:
    if isinstance(data, str):
        return data
    if isinstance(data, list):
        return "; ".join(_stringify_error(x) for x in data)
    if isinstance(data, dict):
        # common structure: {field: ["msg"]}
        parts = []
        for k, v in data.items():
            parts.append(f"{k}: {_stringify_error(v)}")
        return "; ".join(parts) if parts else "Bad request"
    return "Bad request"

