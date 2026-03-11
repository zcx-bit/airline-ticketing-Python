"""JWT helpers.

Mirrors the idea from the provided Java demo (`JwtUtil`):
- HMAC-signed token
- payload contains `id` and `mobile`
- exp ~ 24 hours

We use PyJWT in Python.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict

import jwt
from django.conf import settings


def create_token(*, member_id: int, mobile: str) -> str:
    now = datetime.now(tz=timezone.utc)
    exp = now + timedelta(hours=settings.APP_JWT_EXPIRE_HOURS)
    payload: Dict[str, Any] = {
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "id": member_id,
        "mobile": mobile,
    }
    token = jwt.encode(payload, settings.APP_JWT_SECRET, algorithm="HS256")
    # PyJWT may return str (v2+) or bytes (older). Normalize.
    if isinstance(token, bytes):
        token = token.decode("utf-8")
    return token


def decode_token(token: str) -> Dict[str, Any]:
    return jwt.decode(token, settings.APP_JWT_SECRET, algorithms=["HS256"])

