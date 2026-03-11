from __future__ import annotations

from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request

from apps.ops.serializers import OpsLoginSerializer
from apps.ops.services import OpsAuthService, OpsOverviewService, OpsSerializer
from core.api import ok
from core.ops_auth import OpsJWTAuthentication
from core.ops_permissions import OpsSuperadminWritePermission


@api_view(["POST"])
@permission_classes([AllowAny])
def ops_login(request: Request):
    serializer = OpsLoginSerializer(data=request.data or {})
    serializer.is_valid(raise_exception=True)
    payload = OpsAuthService.login(**serializer.validated_data)
    return ok(payload)


@api_view(["GET"])
@authentication_classes([OpsJWTAuthentication])
@permission_classes([IsAuthenticated])
def ops_me(request: Request):
    return ok({"user": OpsSerializer.user(request.user)})


@api_view(["GET"])
@authentication_classes([OpsJWTAuthentication])
@permission_classes([IsAuthenticated])
def dashboard_summary(request: Request):
    return ok(OpsOverviewService.dashboard_summary())


@api_view(["GET"])
@authentication_classes([OpsJWTAuthentication])
@permission_classes([IsAuthenticated])
def base_overview(request: Request):
    return ok(OpsOverviewService.base_overview())


@api_view(["GET"])
@authentication_classes([OpsJWTAuthentication])
@permission_classes([IsAuthenticated])
def commerce_overview(request: Request):
    status = request.query_params.get("status") or None
    keyword = request.query_params.get("keyword") or None
    return ok(OpsOverviewService.commerce_overview(status=status, keyword=keyword))


@api_view(["GET"])
@authentication_classes([OpsJWTAuthentication])
@permission_classes([IsAuthenticated])
def service_overview(request: Request):
    return ok(OpsOverviewService.service_overview())


@api_view(["GET"])
@authentication_classes([OpsJWTAuthentication])
@permission_classes([IsAuthenticated])
def service_meta(request: Request):
    return ok(OpsOverviewService.fare_rule_meta())


@api_view(["GET"])
@authentication_classes([OpsJWTAuthentication])
@permission_classes([IsAuthenticated])
def journey_overview(request: Request):
    return ok(OpsOverviewService.journey_overview())


@api_view(["GET"])
@authentication_classes([OpsJWTAuthentication])
@permission_classes([IsAuthenticated])
def pricing_overview(request: Request):
    return ok(OpsOverviewService.pricing_overview())


@api_view(["POST"])
@authentication_classes([OpsJWTAuthentication])
@permission_classes([OpsSuperadminWritePermission])
def pricing_train(request: Request):
    params = request.data or {}
    return ok(OpsOverviewService.train_pricing_model(params=params))


@api_view(["POST"])
@authentication_classes([OpsJWTAuthentication])
@permission_classes([OpsSuperadminWritePermission])
def pricing_activate(request: Request, version: str):
    return ok(OpsOverviewService.activate_pricing_model(version=version))


@api_view(["POST"])
@authentication_classes([OpsJWTAuthentication])
@permission_classes([IsAuthenticated])
def pricing_preview(request: Request):
    return ok(OpsOverviewService.pricing_preview(params=request.data or {}))


@api_view(["GET"])
@authentication_classes([OpsJWTAuthentication])
@permission_classes([IsAuthenticated])
def agent_overview(request: Request):
    return ok(OpsOverviewService.agent_overview())


@api_view(["GET"])
@authentication_classes([OpsJWTAuthentication])
@permission_classes([IsAuthenticated])
def observability_overview(request: Request):
    return ok(OpsOverviewService.observability_overview(request_base_url=request.build_absolute_uri("/").rstrip("/")))


@api_view(["GET"])
@authentication_classes([OpsJWTAuthentication])
@permission_classes([IsAuthenticated])
def system_dev_lab(request: Request):
    return ok(OpsOverviewService.system_dev_lab(request_base_url=request.build_absolute_uri("/").rstrip("/")))
