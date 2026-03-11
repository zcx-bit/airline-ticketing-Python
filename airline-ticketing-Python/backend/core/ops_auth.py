from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Optional, Tuple

import jwt
from django.conf import settings
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from apps.ops.models import OpsUser


@dataclass(frozen=True)
class OpsAuthToken:
    raw: str


class OpsJWTAuthentication(BaseAuthentication):
    www_authenticate_realm = "ops-api"

    def authenticate(self, request) -> Optional[Tuple[OpsUser, OpsAuthToken]]:
        raw = self._get_token_from_headers(request)
        if not raw:
            return None

        try:
            payload = decode_ops_token(raw)
        except Exception as exc:  # noqa: BLE001
            raise AuthenticationFailed(f"Invalid ops token: {exc}")

        if payload.get("sub_type") != "ops":
            raise AuthenticationFailed("Invalid ops token subject")

        user_id = payload.get("id")
        if not user_id:
            raise AuthenticationFailed("Invalid ops token payload")

        try:
            user = OpsUser.objects.get(id=user_id, is_active=True)
        except OpsUser.DoesNotExist as exc:
            raise AuthenticationFailed("Ops user not found or inactive") from exc
        return user, OpsAuthToken(raw=raw)

    def authenticate_header(self, request) -> str:
        return 'Bearer realm="%s"' % self.www_authenticate_realm

    @staticmethod
    def _get_token_from_headers(request) -> str | None:
        for header_name in ["x-ops-token", "ops-token", "X-Ops-Token", "Ops-Token"]:
            token = request.headers.get(header_name)
            if token:
                return token.strip()

        auth = request.headers.get("Authorization")
        if not auth:
            return None
        parts = auth.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1].strip()
        return None


def create_ops_token(*, user_id: int, username: str, role: str) -> str:
    now = datetime.now(tz=timezone.utc)
    exp = now + timedelta(hours=int(getattr(settings, "APP_OPS_JWT_EXPIRE_HOURS", 12)))
    payload: dict[str, Any] = {
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "sub_type": "ops",
        "id": user_id,
        "username": username,
        "role": role,
    }
    token = jwt.encode(payload, getattr(settings, "APP_OPS_JWT_SECRET", settings.APP_JWT_SECRET), algorithm="HS256")
    if isinstance(token, bytes):
        token = token.decode("utf-8")
    return token


def decode_ops_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, getattr(settings, "APP_OPS_JWT_SECRET", settings.APP_JWT_SECRET), algorithms=["HS256"])
