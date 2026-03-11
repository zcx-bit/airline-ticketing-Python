from __future__ import annotations

from typing import Any

from rest_framework import status, viewsets
from rest_framework.response import Response


class _EnvelopeMixin:
    def _envelope(self, content: Any = None, *, message: str = "", success: bool = True, status_code: int = 200):
        return Response({"success": success, "message": message, "content": content}, status=status_code)


class EnvelopeModelViewSet(_EnvelopeMixin, viewsets.ModelViewSet):
    """A ModelViewSet that wraps all responses in {success,message,content}."""

    def list(self, request, *args, **kwargs):  # type: ignore[override]
        resp = super().list(request, *args, **kwargs)
        return self._envelope(resp.data)

    def retrieve(self, request, *args, **kwargs):  # type: ignore[override]
        resp = super().retrieve(request, *args, **kwargs)
        return self._envelope(resp.data)

    def create(self, request, *args, **kwargs):  # type: ignore[override]
        resp = super().create(request, *args, **kwargs)
        return self._envelope(resp.data, status_code=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):  # type: ignore[override]
        resp = super().update(request, *args, **kwargs)
        return self._envelope(resp.data)

    def partial_update(self, request, *args, **kwargs):  # type: ignore[override]
        resp = super().partial_update(request, *args, **kwargs)
        return self._envelope(resp.data)

    def destroy(self, request, *args, **kwargs):  # type: ignore[override]
        super().destroy(request, *args, **kwargs)
        return self._envelope(None, status_code=status.HTTP_200_OK)


class EnvelopeReadOnlyModelViewSet(_EnvelopeMixin, viewsets.ReadOnlyModelViewSet):
    """A ReadOnlyModelViewSet that wraps list/retrieve in the common envelope."""

    def list(self, request, *args, **kwargs):  # type: ignore[override]
        resp = super().list(request, *args, **kwargs)
        return self._envelope(resp.data)

    def retrieve(self, request, *args, **kwargs):  # type: ignore[override]
        resp = super().retrieve(request, *args, **kwargs)
        return self._envelope(resp.data)
