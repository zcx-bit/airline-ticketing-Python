from __future__ import annotations

from datetime import datetime, timezone

from django.http import HttpResponse
from rest_framework.decorators import api_view

from core.api import ok
from core.metrics import metrics_content_type, metrics_payload


@api_view(["GET"])
def health(request):
    """Lightweight health check endpoint.

    Used by:
    - local development
    - docker compose health checks
    - k8s readiness/liveness probes later
    """

    return ok(
        {
            "status": "ok",
            "service": "airline-ticketing-m0",
            "time": datetime.now(tz=timezone.utc).isoformat(),
        }
    )



def prometheus_metrics(_request):
    return HttpResponse(metrics_payload(), content_type=metrics_content_type())
