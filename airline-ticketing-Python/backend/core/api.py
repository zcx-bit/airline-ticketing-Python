"""API response helpers.

The attached 12306 demo uses a uniform envelope:

  {"success": true, "message": "", "content": ...}

To minimize frontend changes, we keep the same envelope for all DRF endpoints.
"""

from __future__ import annotations

from typing import Any

from rest_framework.response import Response


def ok(content: Any = None, message: str = "") -> Response:
    return Response({"success": True, "message": message, "content": content})


def fail(message: str, *, content: Any = None, status_code: int = 400) -> Response:
    return Response(
        {"success": False, "message": message, "content": content},
        status=status_code,
    )

