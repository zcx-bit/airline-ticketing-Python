from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Count
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.inventory.services import CabinCapacityService, InventorySnapshot
from apps.offers.pricing_rules import RulePricingEngine, clamp
from apps.orders.models import Order
from apps.pricing.models import PricingModelArtifact, PricingModelStatus
from apps.servicing.models import ServiceRecord, ServiceType
from core.metrics import observe_business_operation, record_business_event
from apps.supply.models import CabinClass, FlightInstance, SeatLayout
from apps.supply.services.instance_generation import generate_flight_instances


CATEGORICAL_FEATURES = [
    "origin_iata",
    "destination_iata",
    "route_code",
    "cabin_class",
    "aircraft_code",
    "airline_code",
]

NUMERIC_FEATURES = [
    "distance_km",
    "days_to_departure",
    "departure_weekday",
    "departure_month",
    "departure_hour",
    "is_weekend",
    "is_peak_hour",
    "cabin_capacity",
    "party_size",
    "adult_count",
    "child_count",
    "infant_count",
    "checked_baggage_pieces",
    "include_seat_selection",
    "search_heat",
    "held_count",
    "confirmed_count",
    "available_estimate",
    "held_ratio",
    "confirmed_ratio",
    "live_load_factor",
    "recent_paid_orders_6h",
    "recent_paid_orders_24h",
    "route_ticketed_orders_7d",
    "route_refund_events_30d",
    "search_to_paid_ratio",
    "route_market_multiplier",
    "route_directional_bias_multiplier",
    "route_weekend_multiplier",
    "route_base_fare_per_km",
    "route_floor_fare",
    "rule_multiplier",
]

ALL_FEATURE_COLUMNS = CATEGORICAL_FEATURES + NUMERIC_FEATURES


@dataclass(frozen=True)
class TrainingDataset:
    rows: list[dict[str, Any]]
    synthetic_rows: int
    observed_rows: int

    @property
    def row_count(self) -> int:
        return len(self.rows)


class PricingOnlineSignalService:
    NAMESPACE = "pricing_online_signals"

    @classmethod
    def snapshot(cls, *, flight_instance: FlightInstance, cabin_class: str) -> dict[str, int]:
        key = (
            f"{cls.NAMESPACE}:{flight_instance.id}:{cabin_class}:"
            f"{timezone.now().strftime('%Y%m%d%H%M')}"
        )
        cached = cache.get(key)
        if cached is not None:
            clone = dict(cached)
            clone["cache_hit"] = True
            return clone

        now = timezone.now()
        route = flight_instance.flight.route
        paid_base = Order.objects.filter(
            flight_instance=flight_instance,
            cabin_class=cabin_class,
            payment_succeeded_at__isnull=False,
        )
        route_base = Order.objects.filter(
            flight_instance__flight__route=route,
            payment_succeeded_at__isnull=False,
        )
        payload = {
            "recent_paid_orders_6h": paid_base.filter(payment_succeeded_at__gte=now - timedelta(hours=6)).count(),
            "recent_paid_orders_24h": paid_base.filter(payment_succeeded_at__gte=now - timedelta(hours=24)).count(),
            "route_ticketed_orders_7d": route_base.filter(ticketed_at__gte=now - timedelta(days=7)).count(),
            "route_refund_events_30d": ServiceRecord.objects.filter(
                order__flight_instance__flight__route=route,
                service_type=ServiceType.REFUND,
                completed_at__gte=now - timedelta(days=30),
            ).count(),
        }
        cache.set(key, payload, timeout=settings.PRICING_ONLINE_SIGNAL_TTL_SECONDS)
        clone = dict(payload)
        clone["cache_hit"] = False
        return clone


class PricingFeatureService:
    @staticmethod
    def _route_code(flight_instance: FlightInstance) -> str:
        route = flight_instance.flight.route
        return f"{route.origin.iata_code}-{route.destination.iata_code}"

    @classmethod
    def compose_feature_row(
        cls,
        *,
        flight_instance: FlightInstance,
        cabin_class: str,
        adult_count: int,
        child_count: int,
        infant_count: int,
        checked_baggage_pieces: int,
        include_seat_selection: bool,
        cabin_capacity: int,
        days_to_departure: int,
        search_heat: int,
        held_count: int,
        confirmed_count: int,
        recent_paid_orders_6h: int,
        recent_paid_orders_24h: int,
        route_ticketed_orders_7d: int,
        route_refund_events_30d: int,
        rule_multiplier: Decimal,
    ) -> dict[str, Any]:
        route = flight_instance.flight.route
        scheduled_time = flight_instance.flight.scheduled_departure_time
        party_size = adult_count + child_count
        available_estimate = max(cabin_capacity - held_count - confirmed_count, 0)
        held_ratio = (held_count / cabin_capacity) if cabin_capacity else 0.0
        confirmed_ratio = (confirmed_count / cabin_capacity) if cabin_capacity else 0.0
        live_load_factor = min(1.0, held_ratio + confirmed_ratio)
        search_to_paid_ratio = recent_paid_orders_24h / max(search_heat, 1)

        return {
            "origin_iata": route.origin.iata_code,
            "destination_iata": route.destination.iata_code,
            "route_code": cls._route_code(flight_instance),
            "cabin_class": cabin_class,
            "aircraft_code": flight_instance.flight.aircraft.code,
            "airline_code": flight_instance.flight.airline_code,
            "distance_km": int(route.distance_km or 800),
            "days_to_departure": int(days_to_departure),
            "departure_weekday": int(flight_instance.departure_date.weekday()),
            "departure_month": int(flight_instance.departure_date.month),
            "departure_hour": int(scheduled_time.hour),
            "is_weekend": int(RulePricingEngine.is_weekend(flight_instance.departure_date)),
            "is_peak_hour": int(RulePricingEngine.is_peak_departure_time(scheduled_time.hour)),
            "cabin_capacity": int(cabin_capacity),
            "party_size": int(party_size),
            "adult_count": int(adult_count),
            "child_count": int(child_count),
            "infant_count": int(infant_count),
            "checked_baggage_pieces": int(checked_baggage_pieces),
            "include_seat_selection": int(bool(include_seat_selection)),
            "search_heat": int(search_heat),
            "held_count": int(held_count),
            "confirmed_count": int(confirmed_count),
            "available_estimate": int(available_estimate),
            "held_ratio": round(held_ratio, 6),
            "confirmed_ratio": round(confirmed_ratio, 6),
            "live_load_factor": round(live_load_factor, 6),
            "recent_paid_orders_6h": int(recent_paid_orders_6h),
            "recent_paid_orders_24h": int(recent_paid_orders_24h),
            "route_ticketed_orders_7d": int(route_ticketed_orders_7d),
            "route_refund_events_30d": int(route_refund_events_30d),
            "search_to_paid_ratio": round(search_to_paid_ratio, 6),
            "route_market_multiplier": float(route.market_multiplier),
            "route_directional_bias_multiplier": float(route.directional_bias_multiplier),
            "route_weekend_multiplier": float(route.weekend_multiplier),
            "route_base_fare_per_km": float(route.base_fare_per_km),
            "route_floor_fare": float(
                RulePricingEngine.route_floor_fare(
                    flight_instance=flight_instance,
                    cabin_class=cabin_class,
                )
            ),
            "rule_multiplier": float(rule_multiplier),
        }

    @classmethod
    def build_offer_feature_row(
        cls,
        *,
        flight_instance: FlightInstance,
        cabin_class: str,
        params: dict[str, Any],
        cabin_capacity: int,
        demand_snapshot: dict[str, Any],
        live_snapshot: InventorySnapshot,
        days_to_departure: int,
        rule_multiplier: Decimal,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        online_signals = PricingOnlineSignalService.snapshot(
            flight_instance=flight_instance,
            cabin_class=cabin_class,
        )
        feature_row = cls.compose_feature_row(
            flight_instance=flight_instance,
            cabin_class=cabin_class,
            adult_count=int(params.get("adult_count", 1)),
            child_count=int(params.get("child_count", 0)),
            infant_count=int(params.get("infant_count", 0)),
            checked_baggage_pieces=int(params.get("checked_baggage_pieces", 0)),
            include_seat_selection=bool(params.get("include_seat_selection", False)),
            cabin_capacity=cabin_capacity,
            days_to_departure=days_to_departure,
            search_heat=int(demand_snapshot.get("route_day_searches", 0) or 0),
            held_count=int(live_snapshot.held_count),
            confirmed_count=int(live_snapshot.confirmed_count),
            recent_paid_orders_6h=int(online_signals["recent_paid_orders_6h"]),
            recent_paid_orders_24h=int(online_signals["recent_paid_orders_24h"]),
            route_ticketed_orders_7d=int(online_signals["route_ticketed_orders_7d"]),
            route_refund_events_30d=int(online_signals["route_refund_events_30d"]),
            rule_multiplier=rule_multiplier,
        )
        return feature_row, online_signals

    @staticmethod
    def extract_search_heat_from_snapshot(pricing_snapshot: dict[str, Any]) -> int:
        for factor in pricing_snapshot.get("factors", []):
            if factor.get("code") != "search_heat":
                continue
            try:
                multiplier = Decimal(str(factor.get("multiplier", "1.000")))
            except Exception:
                return 0
            delta = max(Decimal("0.000"), multiplier - Decimal("1.000"))
            return int((delta / Decimal("0.004")).to_integral_value())
        return 0

    @classmethod
    def build_order_feature_row(cls, *, order: Order) -> dict[str, Any] | None:
        pricing_snapshot = order.pricing_snapshot or {}
        if not pricing_snapshot:
            return None
        try:
            rule_multiplier = Decimal(
                str(pricing_snapshot.get("rule_multiplier") or pricing_snapshot.get("applied_multiplier"))
            )
        except Exception:
            return None
        cabin_capacity, _ = CabinCapacityService.capacity_for_instance(order.flight_instance, order.cabin_class)
        adult_count = int(order.request_snapshot.get("adult_count", 1) or 1)
        child_count = int(order.request_snapshot.get("child_count", 0) or 0)
        infant_count = int(order.request_snapshot.get("infant_count", 0) or 0)
        checked_baggage_pieces = int(order.request_snapshot.get("checked_baggage_pieces", 0) or 0)
        include_seat_selection = bool(order.request_snapshot.get("include_seat_selection", False))
        days_to_departure = max(0, (order.flight_instance.departure_date - order.created_at.date()).days)
        search_heat = cls.extract_search_heat_from_snapshot(pricing_snapshot)
        return cls.compose_feature_row(
            flight_instance=order.flight_instance,
            cabin_class=order.cabin_class,
            adult_count=adult_count,
            child_count=child_count,
            infant_count=infant_count,
            checked_baggage_pieces=checked_baggage_pieces,
            include_seat_selection=include_seat_selection,
            cabin_capacity=cabin_capacity,
            days_to_departure=days_to_departure,
            search_heat=search_heat,
            held_count=0,
            confirmed_count=max(order.passengers.count(), 1),
            recent_paid_orders_6h=0,
            recent_paid_orders_24h=0,
            route_ticketed_orders_7d=0,
            route_refund_events_30d=0,
            rule_multiplier=rule_multiplier,
        )


class PricingTrainingDatasetBuilder:
    @classmethod
    def build(
        cls,
        *,
        days_ahead: int,
        samples_per_instance: int,
        include_order_history: bool,
        random_seed: int,
    ) -> TrainingDataset:
        import numpy as np

        rng = np.random.default_rng(random_seed)
        today = timezone.localdate()
        instances = list(
            FlightInstance.objects.select_related(
                "flight",
                "flight__route",
                "flight__route__origin",
                "flight__route__destination",
                "flight__aircraft",
            ).filter(
                departure_date__gte=today,
                departure_date__lte=today + timedelta(days=days_ahead),
            )
        )
        if not instances:
            raise ValidationError("no flight instances available for pricing training")

        seat_counts = list(
            SeatLayout.objects.values("aircraft_id", "cabin_class").annotate(total=Count("id"))
        )
        cabin_capacity_map = {
            (row["aircraft_id"], row["cabin_class"]): int(row["total"] or 0) for row in seat_counts
        }
        cabins_by_aircraft: dict[int, list[str]] = {}
        for aircraft_id, cabin_class in cabin_capacity_map:
            cabins_by_aircraft.setdefault(int(aircraft_id), []).append(cabin_class)

        rows: list[dict[str, Any]] = []
        synthetic_rows = 0
        for instance in instances:
            aircraft_id = int(instance.flight.aircraft_id)
            for cabin_class in cabins_by_aircraft.get(aircraft_id, [CabinClass.ECONOMY]):
                capacity = cabin_capacity_map.get((aircraft_id, cabin_class), 0)
                if capacity <= 0:
                    continue
                days_to_departure = max(0, (instance.departure_date - today).days)
                for _ in range(samples_per_instance):
                    sample = cls._synthetic_row(
                        rng=rng,
                        flight_instance=instance,
                        cabin_class=cabin_class,
                        cabin_capacity=capacity,
                        days_to_departure=days_to_departure,
                    )
                    rows.append(sample)
                    synthetic_rows += 1

        observed_rows = 0
        if include_order_history:
            for order in Order.objects.select_related(
                "flight_instance",
                "flight_instance__flight",
                "flight_instance__flight__route",
                "flight_instance__flight__route__origin",
                "flight_instance__flight__route__destination",
                "flight_instance__flight__aircraft",
            ).prefetch_related("passengers"):
                feature_row = PricingFeatureService.build_order_feature_row(order=order)
                if feature_row is None:
                    continue
                try:
                    target_multiplier = float(order.pricing_snapshot.get("applied_multiplier"))
                except Exception:
                    continue
                rows.append(
                    {
                        **feature_row,
                        "target_multiplier": target_multiplier,
                        "source_type": "observed_order",
                    }
                )
                observed_rows += 1

        if len(rows) < settings.PRICING_MIN_TRAIN_ROWS:
            raise ValidationError(
                f"insufficient pricing training rows: got {len(rows)}, need >= {settings.PRICING_MIN_TRAIN_ROWS}"
            )
        return TrainingDataset(rows=rows, synthetic_rows=synthetic_rows, observed_rows=observed_rows)

    @classmethod
    def _synthetic_row(
        cls,
        *,
        rng,
        flight_instance: FlightInstance,
        cabin_class: str,
        cabin_capacity: int,
        days_to_departure: int,
    ) -> dict[str, Any]:
        route = flight_instance.flight.route
        base_search_lambda = max(4.0, float(route.market_multiplier) * 20.0)
        lead_time_decay = max(0.35, 1.35 - (days_to_departure / 55.0))
        search_heat = int(rng.poisson(base_search_lambda * lead_time_decay))
        estimated_load_factor = RulePricingEngine.estimate_load_factor(
            flight_instance=flight_instance,
            days_to_departure=days_to_departure,
            route_day_searches=search_heat,
        )
        load_center = float(estimated_load_factor)
        confirmed_ratio = cls._clip_float(load_center + float(rng.normal(0.0, 0.09)), 0.04, 0.97)
        held_ratio = cls._clip_float((search_heat / max(cabin_capacity * 22, 1)) + float(rng.normal(0.0, 0.025)), 0.0, 0.24)
        if confirmed_ratio + held_ratio > 0.98:
            held_ratio = max(0.0, 0.98 - confirmed_ratio)
        confirmed_count = min(cabin_capacity - 1, int(round(cabin_capacity * confirmed_ratio)))
        held_count = min(cabin_capacity - confirmed_count, int(round(cabin_capacity * held_ratio)))

        recent_paid_orders_6h = int(
            min(
                cabin_capacity,
                rng.poisson(max(0.2, search_heat * max(0.018, 0.055 - (days_to_departure / 180.0)))),
            )
        )
        recent_paid_orders_24h = int(
            max(
                recent_paid_orders_6h,
                min(cabin_capacity * 2, recent_paid_orders_6h + rng.poisson(max(0.3, search_heat * 0.03))),
            )
        )
        route_ticketed_orders_7d = int(rng.poisson(max(2.0, float(route.market_multiplier) * 12.0)))
        route_refund_events_30d = int(rng.poisson(max(0.1, route_ticketed_orders_7d * 0.07)))
        adult_count = 1 if rng.random() < 0.74 else 2
        child_count = 1 if rng.random() < 0.12 else 0
        infant_count = 1 if (child_count == 0 and rng.random() < 0.04) else 0
        checked_baggage_pieces = int(rng.integers(0, 3))
        include_seat_selection = bool(rng.random() < (0.68 if cabin_class == CabinClass.ECONOMY else 0.35))
        rule_multiplier = RulePricingEngine.applied_multiplier(
            RulePricingEngine.pricing_factors(
                flight_instance=flight_instance,
                cabin_class=cabin_class,
                days_to_departure=days_to_departure,
                estimated_load_factor=Decimal(str(max(confirmed_ratio + held_ratio, load_center))),
                route_day_searches=search_heat,
            )
        )
        feature_row = PricingFeatureService.compose_feature_row(
            flight_instance=flight_instance,
            cabin_class=cabin_class,
            adult_count=adult_count,
            child_count=child_count,
            infant_count=infant_count,
            checked_baggage_pieces=checked_baggage_pieces,
            include_seat_selection=include_seat_selection,
            cabin_capacity=cabin_capacity,
            days_to_departure=days_to_departure,
            search_heat=search_heat,
            held_count=held_count,
            confirmed_count=confirmed_count,
            recent_paid_orders_6h=recent_paid_orders_6h,
            recent_paid_orders_24h=recent_paid_orders_24h,
            route_ticketed_orders_7d=route_ticketed_orders_7d,
            route_refund_events_30d=route_refund_events_30d,
            rule_multiplier=rule_multiplier,
        )
        hidden_adjustment = cls._hidden_adjustment(feature_row=feature_row, rng=rng)
        target_multiplier = float(
            clamp(
                rule_multiplier * Decimal(str(hidden_adjustment)),
                Decimal("0.820"),
                Decimal("5.400"),
            )
        )
        return {
            **feature_row,
            "target_multiplier": target_multiplier,
            "source_type": "synthetic",
        }

    @classmethod
    def _hidden_adjustment(cls, *, feature_row: dict[str, Any], rng) -> float:
        live_load_factor = float(feature_row["live_load_factor"])
        days_to_departure = int(feature_row["days_to_departure"])
        recent_paid_6h = int(feature_row["recent_paid_orders_6h"])
        recent_paid_24h = int(feature_row["recent_paid_orders_24h"])
        capacity = max(int(feature_row["cabin_capacity"]), 1)
        search_heat = int(feature_row["search_heat"])
        refund_events = int(feature_row["route_refund_events_30d"])
        route_ticketed = max(int(feature_row["route_ticketed_orders_7d"]), 1)
        directional = float(feature_row["route_directional_bias_multiplier"])
        conversion_ratio = recent_paid_24h / max(search_heat, 1)
        burst_ratio = max(0.0, (recent_paid_6h - (search_heat * 0.04)) / capacity)
        refund_drag = refund_events / route_ticketed

        adjustment = 1.0
        adjustment += min(0.14, max(live_load_factor - 0.72, 0.0) * 0.28)
        adjustment += min(0.10, burst_ratio * 2.4)
        adjustment += min(0.08, max(conversion_ratio - 0.10, 0.0) * 0.60)
        adjustment += min(0.06, max(directional - 1.0, 0.0) * 0.85)
        if days_to_departure <= 2 and live_load_factor >= 0.65:
            adjustment += 0.06
        if days_to_departure >= 25 and live_load_factor <= 0.35:
            adjustment -= 0.05
        if search_heat <= 8 and days_to_departure >= 20:
            adjustment -= 0.03
        adjustment -= min(0.05, refund_drag * 0.20)
        adjustment += float(rng.normal(0.0, 0.018))
        return cls._clip_float(adjustment, 0.85, 1.28)

    @staticmethod
    def _clip_float(value: float, min_value: float, max_value: float) -> float:
        return max(min_value, min(max_value, value))


class PricingModelRegistryService:
    @classmethod
    def get_active_model(cls, *, model_key: str = "offer_multiplier") -> PricingModelArtifact | None:
        return (
            PricingModelArtifact.objects.filter(model_key=model_key, is_active=True)
            .order_by("-activated_at", "-trained_at", "-created_at")
            .first()
        )

    @classmethod
    def activate(cls, *, version: str) -> PricingModelArtifact:
        try:
            artifact = PricingModelArtifact.objects.get(version=version)
        except PricingModelArtifact.DoesNotExist as exc:
            raise NotFound("pricing model not found") from exc

        with transaction.atomic():
            PricingModelArtifact.objects.filter(model_key=artifact.model_key, is_active=True).exclude(id=artifact.id).update(
                is_active=False,
                status=PricingModelStatus.READY,
                updated_at=timezone.now(),
            )
            artifact.is_active = True
            artifact.status = PricingModelStatus.ACTIVE
            artifact.activated_at = timezone.now()
            artifact.save(update_fields=["is_active", "status", "activated_at", "updated_at"])
        return artifact

    @classmethod
    @lru_cache(maxsize=8)
    def load_model_payload(cls, version: str, artifact_path: str) -> dict[str, Any]:
        import joblib

        resolved_path = Path(str(artifact_path))
        if not resolved_path.exists():
            fallback_path = Path(settings.PRICING_MODEL_DIR) / resolved_path.name
            if fallback_path.exists():
                resolved_path = fallback_path
                PricingModelArtifact.objects.filter(version=version).update(
                    artifact_path=str(fallback_path),
                    updated_at=timezone.now(),
                )

        payload = joblib.load(resolved_path)
        PricingModelArtifact.objects.filter(version=version).update(last_loaded_at=timezone.now(), updated_at=timezone.now())
        return payload


class PricingModelTrainingService:
    @classmethod
    def train(
        cls,
        *,
        days_ahead: int,
        samples_per_instance: int,
        activate: bool,
        include_order_history: bool,
        ensure_future_instances: bool,
        random_seed: int,
        notes: str = "",
    ) -> dict[str, Any]:
        if ensure_future_instances:
            generate_flight_instances(start_date=timezone.localdate(), days=days_ahead)

        dataset = PricingTrainingDatasetBuilder.build(
            days_ahead=days_ahead,
            samples_per_instance=samples_per_instance,
            include_order_history=include_order_history,
            random_seed=random_seed,
        )

        import pandas as pd
        from sklearn.compose import ColumnTransformer
        from sklearn.ensemble import GradientBoostingRegressor
        from sklearn.metrics import mean_absolute_error, r2_score
        try:
            from sklearn.metrics import root_mean_squared_error
        except ImportError:
            root_mean_squared_error = None
        from sklearn.model_selection import train_test_split
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import OneHotEncoder
        import joblib

        df = pd.DataFrame(dataset.rows)
        missing_columns = [column for column in ALL_FEATURE_COLUMNS + ["target_multiplier"] if column not in df.columns]
        if missing_columns:
            raise ValidationError(f"pricing training dataset missing columns: {missing_columns}")

        X = df[ALL_FEATURE_COLUMNS]
        y = df["target_multiplier"]
        test_size = 0.20 if len(df) >= 20 else 0.10
        X_train, X_valid, y_train, y_valid = train_test_split(
            X,
            y,
            test_size=test_size,
            random_state=random_seed,
        )

        preprocessor = ColumnTransformer(
            transformers=[
                (
                    "cat",
                    OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                    CATEGORICAL_FEATURES,
                ),
                ("num", "passthrough", NUMERIC_FEATURES),
            ]
        )
        pipeline = Pipeline(
            steps=[
                ("preprocess", preprocessor),
                (
                    "regressor",
                    GradientBoostingRegressor(
                        random_state=random_seed,
                        n_estimators=260,
                        learning_rate=0.045,
                        max_depth=3,
                        subsample=0.88,
                    ),
                ),
            ]
        )
        pipeline.fit(X_train, y_train)

        valid_pred = pipeline.predict(X_valid)
        rmse = root_mean_squared_error(y_valid, valid_pred) if root_mean_squared_error else (((y_valid - valid_pred) ** 2).mean() ** 0.5)
        metrics = {
            "train_rows": int(len(X_train)),
            "validation_rows": int(len(X_valid)),
            "mae": round(float(mean_absolute_error(y_valid, valid_pred)), 6),
            "rmse": round(float(rmse), 6),
            "r2": round(float(r2_score(y_valid, valid_pred)), 6),
        }
        trained_at = timezone.now()
        version = f"MLV2_{trained_at.strftime('%Y%m%d%H%M%S')}_{random_seed}"
        artifact_dir = Path(settings.PRICING_MODEL_DIR)
        artifact_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = artifact_dir / f"{version}.joblib"
        dataset_path = artifact_dir / f"{version}.dataset.csv"
        payload = {
            "pipeline": pipeline,
            "feature_columns": ALL_FEATURE_COLUMNS,
            "categorical_features": CATEGORICAL_FEATURES,
            "numeric_features": NUMERIC_FEATURES,
            "trained_at": trained_at.isoformat(),
            "version": version,
            "metrics": metrics,
        }
        joblib.dump(payload, artifact_path)
        df.to_csv(dataset_path, index=False)

        summary = {
            "rows": dataset.row_count,
            "synthetic_rows": dataset.synthetic_rows,
            "observed_rows": dataset.observed_rows,
            "days_ahead": days_ahead,
            "samples_per_instance": samples_per_instance,
            "include_order_history": include_order_history,
            "random_seed": random_seed,
        }
        with transaction.atomic():
            artifact = PricingModelArtifact.objects.create(
                model_key="offer_multiplier",
                version=version,
                algorithm="GradientBoostingRegressor",
                status=PricingModelStatus.ACTIVE if activate else PricingModelStatus.READY,
                is_active=bool(activate),
                artifact_path=str(artifact_path),
                dataset_path=str(dataset_path),
                metrics=metrics,
                training_summary=summary,
                feature_columns=ALL_FEATURE_COLUMNS,
                trained_at=trained_at,
                activated_at=trained_at if activate else None,
                notes=notes,
            )
            if activate:
                PricingModelArtifact.objects.filter(model_key=artifact.model_key, is_active=True).exclude(id=artifact.id).update(
                    is_active=False,
                    status=PricingModelStatus.READY,
                    updated_at=timezone.now(),
                )
        return {
            "artifact": artifact,
            "metrics": metrics,
            "training_summary": summary,
            "artifact_path": str(artifact_path),
            "dataset_path": str(dataset_path),
        }


class PricingInferenceService:
    @classmethod
    def predict_offer_multiplier(
        cls,
        *,
        flight_instance: FlightInstance,
        cabin_class: str,
        params: dict[str, Any],
        cabin_capacity: int,
        demand_snapshot: dict[str, Any],
        live_snapshot: InventorySnapshot,
        days_to_departure: int,
        rule_multiplier: Decimal,
    ) -> dict[str, Any]:
        artifact = PricingModelRegistryService.get_active_model(model_key="offer_multiplier")
        if artifact is None:
            return {
                "used_model": False,
                "fallback_reason": "no active pricing model",
                "source": "rule_fallback",
            }

        feature_row, online_signals = PricingFeatureService.build_offer_feature_row(
            flight_instance=flight_instance,
            cabin_class=cabin_class,
            params=params,
            cabin_capacity=cabin_capacity,
            demand_snapshot=demand_snapshot,
            live_snapshot=live_snapshot,
            days_to_departure=days_to_departure,
            rule_multiplier=rule_multiplier,
        )

        import pandas as pd

        model_payload = PricingModelRegistryService.load_model_payload(artifact.version, artifact.artifact_path)
        pipeline = model_payload["pipeline"]
        prediction_value = float(pipeline.predict(pd.DataFrame([feature_row]))[0])
        predicted_multiplier = clamp(
            Decimal(str(prediction_value)),
            Decimal("0.850"),
            Decimal("5.500"),
        )
        safe_rule_multiplier = max(Decimal("0.001"), Decimal(str(rule_multiplier)))
        raw_adjustment = predicted_multiplier / safe_rule_multiplier
        adjustment_multiplier = clamp(raw_adjustment, Decimal("0.880"), Decimal("1.250"))
        guarded_prediction = clamp(
            safe_rule_multiplier * adjustment_multiplier,
            Decimal("0.850"),
            Decimal("5.500"),
        )
        return {
            "used_model": True,
            "source": "ml_model",
            "model_version": artifact.version,
            "algorithm": artifact.algorithm,
            "predicted_multiplier": guarded_prediction,
            "adjustment_multiplier": adjustment_multiplier,
            "reason": (
                f"Active pricing model {artifact.version} adjusted the rule baseline using "
                f"online search heat, live holds, and recent paid-order signals"
            ),
            "feature_snapshot": {
                "search_heat": feature_row["search_heat"],
                "held_count": feature_row["held_count"],
                "confirmed_count": feature_row["confirmed_count"],
                "recent_paid_orders_6h": feature_row["recent_paid_orders_6h"],
                "recent_paid_orders_24h": feature_row["recent_paid_orders_24h"],
                "live_load_factor": feature_row["live_load_factor"],
                "days_to_departure": feature_row["days_to_departure"],
                "online_signal_cache_hit": online_signals.get("cache_hit", False),
            },
            "training_metrics": artifact.metrics,
        }

    @classmethod
    def preview_offer_context(cls, *, params: dict[str, Any]) -> dict[str, Any]:
        with observe_business_operation("pricing_preview"):
            from apps.inventory.services import FlightInstanceLookupService, InventoryReadService
            from apps.shopping.demand_signals import SearchDemandSignalService

            flight_instance = FlightInstanceLookupService.get_instance_for_sale(params["flight_instance_id"])
            cabin_class = params["cabin_class"]
            cabin_capacity, _ = CabinCapacityService.capacity_for_instance(flight_instance, cabin_class)
            demand_snapshot = SearchDemandSignalService.snapshot(
                origin=flight_instance.flight.route.origin.iata_code,
                destination=flight_instance.flight.route.destination.iata_code,
                departure_date=flight_instance.departure_date,
            )
            live_snapshot = InventoryReadService.snapshot_for_instance(
                flight_instance=flight_instance,
                cabin_class=cabin_class,
                cabin_capacity=cabin_capacity,
            )
            days_to_departure = max(0, (flight_instance.departure_date - timezone.localdate()).days)
            live_load_factor = Decimal("0.00")
            if cabin_capacity > 0:
                live_load_factor = Decimal(live_snapshot.confirmed_count + live_snapshot.held_count) / Decimal(cabin_capacity)
            estimated_load_factor = RulePricingEngine.estimate_load_factor(
                flight_instance=flight_instance,
                days_to_departure=days_to_departure,
                route_day_searches=demand_snapshot["route_day_searches"],
            )
            effective_load_factor = max(live_load_factor, estimated_load_factor)
            rule_multiplier = RulePricingEngine.applied_multiplier(
                RulePricingEngine.pricing_factors(
                    flight_instance=flight_instance,
                    cabin_class=cabin_class,
                    days_to_departure=days_to_departure,
                    estimated_load_factor=effective_load_factor,
                    route_day_searches=demand_snapshot["route_day_searches"],
                )
            )
            inference = cls.predict_offer_multiplier(
                flight_instance=flight_instance,
                cabin_class=cabin_class,
                params=params,
                cabin_capacity=cabin_capacity,
                demand_snapshot=demand_snapshot,
                live_snapshot=live_snapshot,
                days_to_departure=days_to_departure,
                rule_multiplier=rule_multiplier,
            )
            record_business_event(event="pricing_preview", result="success")
            return {
                "rule_multiplier": str(rule_multiplier.quantize(Decimal("0.001"))),
                "inference": {
                    **inference,
                    "predicted_multiplier": str(inference.get("predicted_multiplier", "")),
                    "adjustment_multiplier": str(inference.get("adjustment_multiplier", "")),
                },
            }
