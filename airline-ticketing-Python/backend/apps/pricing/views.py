from __future__ import annotations

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from apps.pricing.models import PricingModelArtifact
from apps.pricing.serializers import (
    PricingModelArtifactSerializer,
    PricingPreviewRequestSerializer,
    TrainPricingModelRequestSerializer,
)
from apps.pricing.services import (
    PricingInferenceService,
    PricingModelRegistryService,
    PricingModelTrainingService,
)
from core.api import ok


@api_view(["GET"])
@permission_classes([AllowAny])
def list_pricing_models(request: Request):
    queryset = PricingModelArtifact.objects.order_by("-trained_at", "-created_at")[:20]
    return ok(PricingModelArtifactSerializer(queryset, many=True).data)


@api_view(["GET"])
@permission_classes([AllowAny])
def active_pricing_model(request: Request):
    artifact = PricingModelRegistryService.get_active_model(model_key="offer_multiplier")
    if artifact is None:
        return ok(None, message="no active pricing model")
    return ok(PricingModelArtifactSerializer(artifact).data)


@api_view(["POST"])
@permission_classes([AllowAny])
def train_pricing_model(request: Request):
    serializer = TrainPricingModelRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    result = PricingModelTrainingService.train(**serializer.validated_data)
    payload = {
        "artifact": PricingModelArtifactSerializer(result["artifact"]).data,
        "metrics": result["metrics"],
        "training_summary": result["training_summary"],
        "artifact_path": result["artifact_path"],
        "dataset_path": result["dataset_path"],
    }
    return Response({"success": True, "message": "", "content": payload}, status=201)


@api_view(["POST"])
@permission_classes([AllowAny])
def activate_pricing_model(request: Request, version: str):
    artifact = PricingModelRegistryService.activate(version=version)
    return ok(PricingModelArtifactSerializer(artifact).data)


@api_view(["POST"])
@permission_classes([AllowAny])
def preview_pricing_model(request: Request):
    serializer = PricingPreviewRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    payload = PricingInferenceService.preview_offer_context(params=serializer.validated_data)
    return ok(payload)
