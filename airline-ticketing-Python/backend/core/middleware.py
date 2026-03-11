from __future__ import annotations

import time

from django.conf import settings

from core.metrics import observe_http_request


class PrometheusMetricsMiddleware:
    """Low-cardinality HTTP instrumentation for Prometheus."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.metrics_path = getattr(settings, "METRICS_PATH", "/metrics") or "/metrics"

    def __call__(self, request):
        if request.path == self.metrics_path:
            return self.get_response(request)

        started = time.perf_counter()
        status_code = 500
        try:
            response = self.get_response(request)
            status_code = getattr(response, "status_code", 200)
            return response
        finally:
            duration = time.perf_counter() - started
            observe_http_request(
                method=request.method,
                view=self._view_label(request),
                status_code=status_code,
                duration_seconds=duration,
            )

    @staticmethod
    def _view_label(request) -> str:
        resolver_match = getattr(request, "resolver_match", None)
        if resolver_match is not None:
            if resolver_match.view_name:
                return resolver_match.view_name
            if resolver_match.route:
                return resolver_match.route
        return request.path or "unknown"
