"""Authentication utilities.

Goal (Milestone 0):
- Be compatible with the provided 12306 demo front-end behavior:
  - It sends a token in request header `token`.
- Keep implementation minimal and decoupled from Django's built-in User model.

We therefore:
- Issue an HMAC JWT containing member `id` and `mobile`.
- Decode it on each request and attach a `Member` instance as DRF `request.user`.

This is NOT production-grade yet:
- No refresh tokens
- No revocation list
- No rotating secrets

But it's perfect for bootstrapping the project and for quickly reusing the demo Vue UI.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from apps.member.models import Member
from core.jwt_utils import decode_token


@dataclass(frozen=True)
class AuthToken:
    raw: str


class MemberJWTAuthentication(BaseAuthentication):
    """Authenticate via header `token` (or `Authorization: Bearer <token>`).

    Returns a `Member` instance as the authenticated principal.
    """

    www_authenticate_realm = "api"

    def authenticate(self, request) -> Optional[Tuple[Member, AuthToken]]:
        raw = self._get_token_from_headers(request)
        if not raw:
            return None

        try:
            payload = decode_token(raw)
        except Exception as e:  # noqa: BLE001
            raise AuthenticationFailed(f"Invalid token: {e}")

        member_id = payload.get("id")
        if not member_id:
            raise AuthenticationFailed("Invalid token payload: missing id")

        try:
            member = Member.objects.get(id=member_id)
        except Member.DoesNotExist:
            raise AuthenticationFailed("Member not found")

        # DRF expects request.user to have is_authenticated = True.
        return member, AuthToken(raw=raw)

    def authenticate_header(self, request) -> str:
        return 'Bearer realm="%s"' % self.www_authenticate_realm

    @staticmethod
    def _get_token_from_headers(request) -> str | None:
        token = request.headers.get("token")
        if token:
            return token.strip()

        auth = request.headers.get("Authorization")
        if not auth:
            return None

        parts = auth.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1].strip()
        return None

