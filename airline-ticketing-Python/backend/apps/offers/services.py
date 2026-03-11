from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.inventory.services import CabinCapacityService, FlightInstanceLookupService, InventoryReadService
from apps.offers.pricing_rules import (
    RULE_PRICING_MODEL_VERSION,
    PricingFactor,
    RulePricingEngine,
    decimal_str,
)
from apps.shopping.demand_signals import SearchDemandSignalService
from apps.supply.models import FlightInstance
from core.metrics import observe_business_operation, record_business_event, record_offer_quote


OFFER_CACHE_NAMESPACE = "offer_quote"


class OfferQuoteService:
    @classmethod
    def quote(cls, params: dict[str, Any]) -> dict[str, Any]:
        with observe_business_operation("offer_quote"):
            flight_instance = FlightInstanceLookupService.get_instance_for_sale(params["flight_instance_id"])
            cabin_class = params["cabin_class"]
            seated_travelers = params["adult_count"] + params["child_count"]

            cabin_capacity, aircraft_capacity = CabinCapacityService.capacity_for_instance(
                flight_instance, cabin_class
            )
            demand_snapshot = SearchDemandSignalService.snapshot(
                origin=flight_instance.flight.route.origin.iata_code,
                destination=flight_instance.flight.route.destination.iata_code,
                departure_date=flight_instance.departure_date,
            )

            days_to_departure = (flight_instance.departure_date - timezone.localdate()).days
            if days_to_departure < 0:
                raise ValidationError("cannot quote offers for past departure dates")

            estimated_load_factor = RulePricingEngine.estimate_load_factor(
                flight_instance=flight_instance,
                days_to_departure=days_to_departure,
                route_day_searches=demand_snapshot["route_day_searches"],
            )
            rule_available_estimate = RulePricingEngine.estimate_available_seats(cabin_capacity, estimated_load_factor)
            live_snapshot = InventoryReadService.snapshot_for_instance(
                flight_instance=flight_instance,
                cabin_class=cabin_class,
                cabin_capacity=cabin_capacity,
            )
            if cabin_capacity < seated_travelers:
                raise ValidationError("requested cabin cannot seat the requested number of travelers")
            if live_snapshot.available < seated_travelers:
                raise ValidationError(
                    f"insufficient live inventory for requested cabin; available={live_snapshot.available}"
                )

            live_load_factor = Decimal("0.00")
            if cabin_capacity > 0:
                live_load_factor = Decimal(live_snapshot.confirmed_count + live_snapshot.held_count) / Decimal(cabin_capacity)
            effective_load_factor = max(estimated_load_factor, live_load_factor)

            rule_factors = RulePricingEngine.pricing_factors(
                flight_instance=flight_instance,
                cabin_class=cabin_class,
                days_to_departure=days_to_departure,
                estimated_load_factor=effective_load_factor,
                route_day_searches=demand_snapshot["route_day_searches"],
            )
            rule_multiplier = RulePricingEngine.applied_multiplier(rule_factors)

            inference = cls._ml_inference(
                flight_instance=flight_instance,
                cabin_class=cabin_class,
                params=params,
                cabin_capacity=cabin_capacity,
                demand_snapshot=demand_snapshot,
                live_snapshot=live_snapshot,
                days_to_departure=days_to_departure,
                rule_multiplier=rule_multiplier,
            )

            pricing_factors = list(rule_factors)
            pricing_model = RULE_PRICING_MODEL_VERSION
            if inference.get("used_model"):
                adjustment_multiplier = inference["adjustment_multiplier"]
                pricing_factors.append(
                    PricingFactor(
                        code="ml_v2",
                        label="ML model adjustment",
                        multiplier=adjustment_multiplier,
                        reason=inference["reason"],
                    )
                )
                pricing_model = "ML_V2"

            adult_base_fare = RulePricingEngine.adult_base_fare(
                flight_instance=flight_instance,
                cabin_class=cabin_class,
                factors=pricing_factors,
            )
            pricing = RulePricingEngine.price_breakdown(
                params=params,
                flight_instance=flight_instance,
                cabin_class=cabin_class,
                adult_base_fare=adult_base_fare,
                pricing_factors=pricing_factors,
                pricing_model=pricing_model,
                extra_metadata={
                    "rule_multiplier": decimal_str(rule_multiplier, quantize=Decimal("0.001")),
                    "predicted_multiplier": decimal_str(
                        RulePricingEngine.applied_multiplier(pricing_factors),
                        quantize=Decimal("0.001"),
                    ),
                    "inference": cls._serialize_inference(inference),
                },
            )

            now = timezone.now()
            expires_at = now + timedelta(seconds=settings.OFFER_QUOTE_TTL_SECONDS)
            offer_id = f"ofr_{uuid4().hex[:24]}"

            payload = {
                "offer_id": offer_id,
                "status": "ACTIVE",
                "offer_version": pricing_model,
                "currency": settings.OFFER_DEFAULT_CURRENCY,
                "computed_at": now.isoformat(),
                "expires_at": expires_at.isoformat(),
                "remaining_seconds": settings.OFFER_QUOTE_TTL_SECONDS,
                "request": {
                    **params,
                    "seated_travelers": seated_travelers,
                },
                "flight": cls._flight_snapshot(flight_instance),
                "inventory": {
                    "cabin_class": cabin_class,
                    "cabin_capacity": cabin_capacity,
                    "aircraft_capacity": aircraft_capacity,
                    "available_estimate": live_snapshot.available,
                    "rule_available_estimate": rule_available_estimate,
                    "confirmed_count": live_snapshot.confirmed_count,
                    "held_count": live_snapshot.held_count,
                    "estimated_load_factor": decimal_str(effective_load_factor),
                    "source": live_snapshot.source,
                    "is_real_time": live_snapshot.is_real_time,
                    "consistency": live_snapshot.consistency,
                },
                "demand_signals": {
                    **demand_snapshot,
                    "days_to_departure": days_to_departure,
                },
                "pricing": pricing,
                "fare_rules_snapshot": cls._fare_rules_snapshot(flight_instance, cabin_class),
            }
            cache.set(cls._cache_key(offer_id), payload, timeout=settings.OFFER_QUOTE_TTL_SECONDS)
            record_offer_quote(
                offer_version=pricing_model,
                cabin_class=cabin_class,
                grand_total=pricing.get("grand_total") or 0,
            )
            record_business_event(event="offer_quote", result="success")
            return payload

    @classmethod
    def get_offer(cls, offer_id: str) -> dict[str, Any]:
        payload = cache.get(cls._cache_key(offer_id))
        if payload is None:
            raise NotFound("offer not found or expired")

        clone = dict(payload)
        expires_at = datetime.fromisoformat(clone["expires_at"])
        if timezone.is_naive(expires_at):
            expires_at = timezone.make_aware(expires_at, timezone.get_current_timezone())
        remaining_seconds = max(0, int((expires_at - timezone.now()).total_seconds()))
        if remaining_seconds <= 0:
            cache.delete(cls._cache_key(offer_id))
            raise NotFound("offer not found or expired")
        clone["remaining_seconds"] = remaining_seconds

        try:
            flight_instance = FlightInstanceLookupService.get_instance_for_sale(
                clone["flight"]["flight_instance_id"]
            )
            live_snapshot = InventoryReadService.snapshot_for_instance(
                flight_instance=flight_instance,
                cabin_class=clone["request"]["cabin_class"],
                cabin_capacity=int(clone["inventory"]["cabin_capacity"]),
            )
            live_inventory = dict(clone.get("inventory") or {})
            live_inventory.update(
                {
                    "available_estimate": live_snapshot.available,
                    "confirmed_count": live_snapshot.confirmed_count,
                    "held_count": live_snapshot.held_count,
                    "source": live_snapshot.source,
                    "is_real_time": live_snapshot.is_real_time,
                    "consistency": live_snapshot.consistency,
                }
            )
            clone["inventory"] = live_inventory
        except Exception:
            pass
        return clone

    @classmethod
    def _ml_inference(
        cls,
        *,
        flight_instance: FlightInstance,
        cabin_class: str,
        params: dict[str, Any],
        cabin_capacity: int,
        demand_snapshot: dict[str, Any],
        live_snapshot,
        days_to_departure: int,
        rule_multiplier: Decimal,
    ) -> dict[str, Any]:
        if not settings.PRICING_ENABLE_ML:
            return {
                "used_model": False,
                "fallback_reason": "pricing ML disabled by settings",
            }

        try:
            from apps.pricing.services import PricingInferenceService

            return PricingInferenceService.predict_offer_multiplier(
                flight_instance=flight_instance,
                cabin_class=cabin_class,
                params=params,
                cabin_capacity=cabin_capacity,
                demand_snapshot=demand_snapshot,
                live_snapshot=live_snapshot,
                days_to_departure=days_to_departure,
                rule_multiplier=rule_multiplier,
            )
        except Exception as exc:
            return {
                "used_model": False,
                "fallback_reason": f"pricing inference unavailable: {exc.__class__.__name__}",
            }

    @staticmethod
    def _serialize_inference(inference: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "used_model": bool(inference.get("used_model")),
            "fallback_reason": inference.get("fallback_reason", ""),
            "model_version": inference.get("model_version"),
            "algorithm": inference.get("algorithm"),
            "source": inference.get("source", "rule_fallback"),
        }
        if inference.get("feature_snapshot"):
            payload["feature_snapshot"] = inference["feature_snapshot"]
        if inference.get("training_metrics"):
            payload["training_metrics"] = inference["training_metrics"]
        if inference.get("adjustment_multiplier") is not None:
            payload["adjustment_multiplier"] = decimal_str(
                inference["adjustment_multiplier"], quantize=Decimal("0.001")
            )
        return payload

    @staticmethod
    def _flight_snapshot(flight_instance: FlightInstance) -> dict[str, Any]:
        flight = flight_instance.flight
        return {
            "flight_instance_id": flight_instance.id,
            "flight_id": flight.id,
            "flight_display": f"{flight.airline_code}{flight.flight_no}",
            "departure_date": flight_instance.departure_date.isoformat(),
            "scheduled_departure_time": flight.scheduled_departure_time.isoformat(),
            "scheduled_arrival_time": flight.scheduled_arrival_time.isoformat(),
            "origin": {
                "iata_code": flight.route.origin.iata_code,
                "name": flight.route.origin.name,
                "city": flight.route.origin.city,
            },
            "destination": {
                "iata_code": flight.route.destination.iata_code,
                "name": flight.route.destination.name,
                "city": flight.route.destination.city,
            },
            "aircraft": {
                "code": flight.aircraft.code,
                "model": flight.aircraft.model,
            },
        }

    @staticmethod
    def _fare_rules_snapshot(flight_instance: FlightInstance, cabin_class: str) -> dict[str, Any]:
        from apps.servicing.services import FareRuleResolverService

        return FareRuleResolverService.snapshot_for_offer(
            flight_instance=flight_instance,
            cabin_class=cabin_class,
        )

    @staticmethod
    def _cache_key(offer_id: str) -> str:
        return f"{OFFER_CACHE_NAMESPACE}:{offer_id}"
