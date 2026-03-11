from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from core.views import health, prometheus_metrics

METRICS_PATH = (getattr(settings, "METRICS_PATH", "/metrics") or "/metrics").lstrip("/")

urlpatterns = [
    path("admin/", admin.site.urls),

    # health / metrics
    path("health", health, name="health"),
    path(METRICS_PATH, prometheus_metrics, name="metrics"),

    # Compatibility prefixes with the attached Java demo
    path("member/", include("apps.member.urls")),
    path("business/", include("apps.supply.urls")),
    path("business/", include("apps.shopping.urls")),
    path("business/", include("apps.offers.urls")),
    path("business/", include("apps.inventory.urls")),
    path("business/", include("apps.orders.urls")),
    path("business/", include("apps.servicing.urls")),
    path("business/", include("apps.journey.urls")),
    path("business/", include("apps.pricing.urls")),
    path("business/", include("apps.agent.urls")),

    # Operations console
    path("ops/", include("apps.ops.urls")),
]

