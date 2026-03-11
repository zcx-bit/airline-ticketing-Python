from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.ops import views, viewsets

base_router = DefaultRouter()
base_router.register(r"airports", viewsets.OpsAirportViewSet, basename="ops-airport")
base_router.register(r"routes", viewsets.OpsRouteViewSet, basename="ops-route")
base_router.register(r"aircraft", viewsets.OpsAircraftViewSet, basename="ops-aircraft")
base_router.register(r"flights", viewsets.OpsFlightViewSet, basename="ops-flight")
base_router.register(r"flight-instances", viewsets.OpsFlightInstanceViewSet, basename="ops-flight-instance")

commerce_router = DefaultRouter()
commerce_router.register(r"orders", viewsets.OpsOrderViewSet, basename="ops-order")
commerce_router.register(r"payments", viewsets.OpsPaymentRecordViewSet, basename="ops-payment")

service_router = DefaultRouter()
service_router.register(r"fare-rules", viewsets.OpsFareRuleProfileViewSet, basename="ops-fare-rule")
service_router.register(r"records", viewsets.OpsServiceRecordViewSet, basename="ops-service-record")

journey_router = DefaultRouter()
journey_router.register(r"seat-assignments", viewsets.OpsSeatAssignmentViewSet, basename="ops-seat-assignment")
journey_router.register(r"checkins", viewsets.OpsCheckinViewSet, basename="ops-checkin")
journey_router.register(r"baggage-purchases", viewsets.OpsBaggagePurchaseViewSet, basename="ops-baggage-purchase")

agent_router = DefaultRouter()
agent_router.register(r"sessions", viewsets.OpsAgentSessionViewSet, basename="ops-agent-session")
agent_router.register(r"runs", viewsets.OpsAgentRunViewSet, basename="ops-agent-run")

urlpatterns = [
    path("api/v1/auth/login/", views.ops_login),
    path("api/v1/auth/me/", views.ops_me),
    path("api/v1/dashboard/summary/", views.dashboard_summary),
    path("api/v1/base/overview/", views.base_overview),
    path("api/v1/base/", include(base_router.urls)),
    path("api/v1/commerce/overview/", views.commerce_overview),
    path("api/v1/commerce/", include(commerce_router.urls)),
    path("api/v1/service/overview/", views.service_overview),
    path("api/v1/service/meta/", views.service_meta),
    path("api/v1/service/", include(service_router.urls)),
    path("api/v1/journey/overview/", views.journey_overview),
    path("api/v1/journey/", include(journey_router.urls)),
    path("api/v1/pricing/overview/", views.pricing_overview),
    path("api/v1/pricing/train/", views.pricing_train),
    path("api/v1/pricing/models/<str:version>/activate/", views.pricing_activate),
    path("api/v1/pricing/preview/", views.pricing_preview),
    path("api/v1/agent/overview/", views.agent_overview),
    path("api/v1/agent/", include(agent_router.urls)),
    path("api/v1/observability/overview/", views.observability_overview),
    path("api/v1/system/dev-lab/", views.system_dev_lab),
]
