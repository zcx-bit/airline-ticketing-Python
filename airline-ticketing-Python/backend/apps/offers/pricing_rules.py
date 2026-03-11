from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from functools import reduce
from operator import mul
from typing import Any

from apps.supply.models import CabinClass, FlightInstance


RULE_PRICING_MODEL_VERSION = "RULE_V1"
_TWO_DP = Decimal("0.01")
_THREE_DP = Decimal("0.001")

CABIN_MULTIPLIERS = {
    CabinClass.ECONOMY: Decimal("1.000"),
    CabinClass.PREMIUM_ECONOMY: Decimal("1.350"),
    CabinClass.BUSINESS: Decimal("2.350"),
    CabinClass.FIRST: Decimal("4.000"),
}

MIN_BASE_FARE_BY_CABIN = {
    CabinClass.ECONOMY: Decimal("280.00"),
    CabinClass.PREMIUM_ECONOMY: Decimal("460.00"),
    CabinClass.BUSINESS: Decimal("980.00"),
    CabinClass.FIRST: Decimal("1680.00"),
}

SEAT_SELECTION_FEE_BY_CABIN = {
    CabinClass.ECONOMY: Decimal("35.00"),
    CabinClass.PREMIUM_ECONOMY: Decimal("68.00"),
    CabinClass.BUSINESS: Decimal("0.00"),
    CabinClass.FIRST: Decimal("0.00"),
}

BAGGAGE_FEE_BY_CABIN = {
    CabinClass.ECONOMY: Decimal("90.00"),
    CabinClass.PREMIUM_ECONOMY: Decimal("70.00"),
    CabinClass.BUSINESS: Decimal("50.00"),
    CabinClass.FIRST: Decimal("0.00"),
}


@dataclass(frozen=True)
class PricingFactor:
    code: str
    label: str
    multiplier: Decimal
    reason: str

    def as_dict(self) -> dict[str, str]:
        return {
            "code": self.code,
            "label": self.label,
            "multiplier": decimal_str(self.multiplier, quantize=_THREE_DP),
            "reason": self.reason,
        }


class RulePricingEngine:
    """Rule-based pricing engine used as both fallback and ML baseline."""

    @classmethod
    def estimate_load_factor(
        cls,
        *,
        flight_instance: FlightInstance,
        days_to_departure: int,
        route_day_searches: int,
    ) -> Decimal:
        if days_to_departure >= 45:
            base = Decimal("0.20")
        elif days_to_departure >= 30:
            base = Decimal("0.28")
        elif days_to_departure >= 15:
            base = Decimal("0.42")
        elif days_to_departure >= 8:
            base = Decimal("0.56")
        elif days_to_departure >= 4:
            base = Decimal("0.68")
        elif days_to_departure >= 2:
            base = Decimal("0.80")
        elif days_to_departure == 1:
            base = Decimal("0.88")
        else:
            base = Decimal("0.92")

        route = flight_instance.flight.route
        market_adj = (Decimal(str(route.market_multiplier)) - Decimal("1.000")) * Decimal("0.35")
        directional_adj = (Decimal(str(route.directional_bias_multiplier)) - Decimal("1.000")) * Decimal("0.22")
        weekend_adj = Decimal("0.05") if cls.is_weekend(flight_instance.departure_date) else Decimal("0.00")
        peak_hour_adj = Decimal("0.04") if cls.is_peak_departure_time(flight_instance.flight.scheduled_departure_time.hour) else Decimal("0.00")
        search_heat_adj = min(Decimal(route_day_searches) / Decimal("150"), Decimal("0.15"))

        estimate = base + market_adj + directional_adj + weekend_adj + peak_hour_adj + search_heat_adj
        return clamp(estimate, Decimal("0.12"), Decimal("0.97"))

    @classmethod
    def pricing_factors(
        cls,
        *,
        flight_instance: FlightInstance,
        cabin_class: str,
        days_to_departure: int,
        estimated_load_factor: Decimal,
        route_day_searches: int,
    ) -> list[PricingFactor]:
        route = flight_instance.flight.route
        return [
            PricingFactor(
                code="cabin",
                label="Cabin multiplier",
                multiplier=CABIN_MULTIPLIERS[cabin_class],
                reason=f"{cabin_class} cabin pricing ladder",
            ),
            PricingFactor(
                code="market",
                label="Market multiplier",
                multiplier=Decimal(str(route.market_multiplier)),
                reason="Long-term route demand level configured on Route",
            ),
            PricingFactor(
                code="directional_bias",
                label="Directional bias",
                multiplier=Decimal(str(route.directional_bias_multiplier)),
                reason="Directional demand imbalance between outbound / return markets",
            ),
            PricingFactor(
                code="advance_purchase",
                label="Advance purchase",
                multiplier=cls.advance_purchase_multiplier(days_to_departure),
                reason=cls.advance_purchase_reason(days_to_departure),
            ),
            PricingFactor(
                code="weekend",
                label="Weekend uplift",
                multiplier=Decimal(str(route.weekend_multiplier)) if cls.is_weekend(flight_instance.departure_date) else Decimal("1.000"),
                reason=(
                    "Weekend departures usually price above midweek flights"
                    if cls.is_weekend(flight_instance.departure_date)
                    else "Midweek departure"
                ),
            ),
            PricingFactor(
                code="peak_hour",
                label="Peak hour uplift",
                multiplier=Decimal("1.050") if cls.is_peak_departure_time(flight_instance.flight.scheduled_departure_time.hour) else Decimal("1.000"),
                reason=(
                    "Morning/evening peak departure slot"
                    if cls.is_peak_departure_time(flight_instance.flight.scheduled_departure_time.hour)
                    else "Off-peak departure slot"
                ),
            ),
            PricingFactor(
                code="scarcity",
                label="Scarcity uplift",
                multiplier=cls.scarcity_multiplier(estimated_load_factor, days_to_departure),
                reason=cls.scarcity_reason(estimated_load_factor, days_to_departure),
            ),
            PricingFactor(
                code="search_heat",
                label="Shopping heat uplift",
                multiplier=cls.search_heat_multiplier(route_day_searches),
                reason=f"Recent route-day shopping count = {route_day_searches}",
            ),
        ]

    @classmethod
    def applied_multiplier(cls, factors: list[PricingFactor]) -> Decimal:
        return reduce(mul, (factor.multiplier for factor in factors), Decimal("1.000"))

    @classmethod
    def route_floor_fare(cls, *, flight_instance: FlightInstance, cabin_class: str) -> Decimal:
        route = flight_instance.flight.route
        distance_km = Decimal(str(route.distance_km or 800))
        base_fare_per_km = Decimal(str(route.base_fare_per_km))
        return money(max(distance_km * base_fare_per_km, MIN_BASE_FARE_BY_CABIN[cabin_class]))

    @classmethod
    def adult_base_fare(
        cls,
        *,
        flight_instance: FlightInstance,
        cabin_class: str,
        factors: list[PricingFactor],
    ) -> Decimal:
        return money(cls.route_floor_fare(flight_instance=flight_instance, cabin_class=cabin_class) * cls.applied_multiplier(factors))

    @classmethod
    def price_breakdown(
        cls,
        *,
        params: dict[str, Any],
        flight_instance: FlightInstance,
        cabin_class: str,
        adult_base_fare: Decimal,
        pricing_factors: list[PricingFactor],
        pricing_model: str = RULE_PRICING_MODEL_VERSION,
        extra_metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        route = flight_instance.flight.route
        adult_count = int(params["adult_count"])
        child_count = int(params["child_count"])
        infant_count = int(params["infant_count"])
        seated_travelers = adult_count + child_count

        adult_tax = money(Decimal(str(route.base_airport_fee)))
        adult_fee = money(Decimal(str(route.fuel_surcharge)))
        child_base = money(adult_base_fare * Decimal("0.750"))
        child_tax = money(adult_tax * Decimal("0.750"))
        child_fee = money(adult_fee * Decimal("0.500"))
        infant_base = money(adult_base_fare * Decimal("0.100"))
        infant_tax = money(adult_tax * Decimal("0.250"))
        infant_fee = Decimal("0.00")

        per_passenger = {
            "adult": cls.passenger_bucket(
                count=adult_count,
                unit_base_fare=adult_base_fare,
                unit_tax=adult_tax,
                unit_fee=adult_fee,
            ),
            "child": cls.passenger_bucket(
                count=child_count,
                unit_base_fare=child_base,
                unit_tax=child_tax,
                unit_fee=child_fee,
            ),
            "infant": cls.passenger_bucket(
                count=infant_count,
                unit_base_fare=infant_base,
                unit_tax=infant_tax,
                unit_fee=infant_fee,
            ),
        }

        fare_subtotal = sum((Decimal(bucket["base_fare_total"]) for bucket in per_passenger.values()), Decimal("0.00"))
        tax_subtotal = sum((Decimal(bucket["tax_total"]) for bucket in per_passenger.values()), Decimal("0.00"))
        fee_subtotal = sum((Decimal(bucket["fee_total"]) for bucket in per_passenger.values()), Decimal("0.00"))

        ancillaries: list[dict[str, Any]] = []
        ancillary_subtotal = Decimal("0.00")
        baggage_pieces = int(params["checked_baggage_pieces"])
        if baggage_pieces > 0:
            baggage_unit = money(BAGGAGE_FEE_BY_CABIN[cabin_class])
            baggage_total = money(baggage_unit * baggage_pieces)
            ancillary_subtotal += baggage_total
            ancillaries.append(
                {
                    "code": "CHECKED_BAGGAGE",
                    "label": "Checked baggage",
                    "quantity": baggage_pieces,
                    "unit_price": decimal_str(baggage_unit),
                    "total": decimal_str(baggage_total),
                }
            )
        if params["include_seat_selection"] and seated_travelers > 0:
            seat_unit = money(SEAT_SELECTION_FEE_BY_CABIN[cabin_class])
            seat_total = money(seat_unit * seated_travelers)
            ancillary_subtotal += seat_total
            ancillaries.append(
                {
                    "code": "SEAT_SELECTION",
                    "label": "Seat selection",
                    "quantity": seated_travelers,
                    "unit_price": decimal_str(seat_unit),
                    "total": decimal_str(seat_total),
                }
            )

        grand_total = money(fare_subtotal + tax_subtotal + fee_subtotal + ancillary_subtotal)
        applied_multiplier = cls.applied_multiplier(pricing_factors)
        payload: dict[str, Any] = {
            "pricing_model": pricing_model,
            "route_floor_fare": decimal_str(
                cls.route_floor_fare(flight_instance=flight_instance, cabin_class=cabin_class)
            ),
            "applied_multiplier": decimal_str(applied_multiplier, quantize=_THREE_DP),
            "fare_subtotal": decimal_str(fare_subtotal),
            "tax_subtotal": decimal_str(tax_subtotal),
            "fee_subtotal": decimal_str(fee_subtotal),
            "ancillary_subtotal": decimal_str(ancillary_subtotal),
            "grand_total": decimal_str(grand_total),
            "per_passenger": per_passenger,
            "ancillaries": ancillaries,
            "factors": [factor.as_dict() for factor in pricing_factors],
        }
        if extra_metadata:
            payload.update(extra_metadata)
        return payload

    @staticmethod
    def passenger_bucket(*, count: int, unit_base_fare: Decimal, unit_tax: Decimal, unit_fee: Decimal) -> dict[str, Any]:
        base_fare_total = money(unit_base_fare * count)
        tax_total = money(unit_tax * count)
        fee_total = money(unit_fee * count)
        subtotal = money(base_fare_total + tax_total + fee_total)
        return {
            "count": count,
            "unit_base_fare": decimal_str(unit_base_fare),
            "unit_tax": decimal_str(unit_tax),
            "unit_fee": decimal_str(unit_fee),
            "base_fare_total": decimal_str(base_fare_total),
            "tax_total": decimal_str(tax_total),
            "fee_total": decimal_str(fee_total),
            "subtotal": decimal_str(subtotal),
        }

    @staticmethod
    def advance_purchase_multiplier(days_to_departure: int) -> Decimal:
        if days_to_departure >= 30:
            return Decimal("0.940")
        if days_to_departure >= 15:
            return Decimal("1.000")
        if days_to_departure >= 7:
            return Decimal("1.100")
        if days_to_departure >= 3:
            return Decimal("1.180")
        if days_to_departure >= 1:
            return Decimal("1.300")
        return Decimal("1.420")

    @staticmethod
    def advance_purchase_reason(days_to_departure: int) -> str:
        if days_to_departure >= 30:
            return "Booked 30+ days in advance; early-booking discount applied"
        if days_to_departure >= 15:
            return "Booked 15-29 days in advance; neutral advance-purchase bucket"
        if days_to_departure >= 7:
            return "Booked 7-14 days before departure"
        if days_to_departure >= 3:
            return "Booked 3-6 days before departure; late-booking uplift"
        if days_to_departure >= 1:
            return "Booked 1-2 days before departure; sharp late-booking uplift"
        return "Same-day departure; highest late-booking uplift bucket"

    @staticmethod
    def scarcity_multiplier(estimated_load_factor: Decimal, days_to_departure: int) -> Decimal:
        if estimated_load_factor >= Decimal("0.92"):
            return Decimal("1.320")
        if estimated_load_factor >= Decimal("0.84"):
            return Decimal("1.220")
        if estimated_load_factor >= Decimal("0.72"):
            return Decimal("1.120")
        if estimated_load_factor <= Decimal("0.30") and days_to_departure >= 30:
            return Decimal("0.950")
        return Decimal("1.000")

    @staticmethod
    def scarcity_reason(estimated_load_factor: Decimal, days_to_departure: int) -> str:
        if estimated_load_factor >= Decimal("0.92"):
            return "Estimated remaining seats are very tight"
        if estimated_load_factor >= Decimal("0.84"):
            return "Estimated seat inventory is under pressure"
        if estimated_load_factor >= Decimal("0.72"):
            return "Estimated seat inventory is above the warm threshold"
        if estimated_load_factor <= Decimal("0.30") and days_to_departure >= 30:
            return "Long lead time and low estimated load; slight discount to stimulate demand"
        return "No scarcity adjustment"

    @staticmethod
    def search_heat_multiplier(route_day_searches: int) -> Decimal:
        uplift = min(Decimal(route_day_searches) * Decimal("0.004"), Decimal("0.180"))
        return Decimal("1.000") + uplift

    @staticmethod
    def estimate_available_seats(cabin_capacity: int, estimated_load_factor: Decimal) -> int:
        sold_estimate = int((Decimal(cabin_capacity) * estimated_load_factor).to_integral_value(rounding=ROUND_HALF_UP))
        return max(cabin_capacity - sold_estimate, 1)

    @staticmethod
    def is_weekend(departure_date) -> bool:
        return departure_date.weekday() >= 5

    @staticmethod
    def is_peak_departure_time(hour: int) -> bool:
        return 7 <= hour < 10 or 17 <= hour < 21


def money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(value).quantize(_TWO_DP, rounding=ROUND_HALF_UP)


def decimal_str(value: Decimal | int | float | str, *, quantize: Decimal = _TWO_DP) -> str:
    return str(Decimal(value).quantize(quantize, rounding=ROUND_HALF_UP))


def clamp(value: Decimal, min_value: Decimal, max_value: Decimal) -> Decimal:
    return max(min_value, min(value, max_value))
