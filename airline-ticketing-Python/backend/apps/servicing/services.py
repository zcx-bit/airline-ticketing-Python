from __future__ import annotations

import secrets
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.inventory.services import InventoryHoldService
from apps.journey.services import JourneyBaggageService, JourneyOrderGuardService, JourneySeatService
from apps.member.models import Member
from apps.offers.services import OfferQuoteService
from apps.orders.models import Order, OrderPassenger, OrderStatus, OrderTicket, TicketStatus
from apps.orders.serializers import OrderDetailSerializer
from apps.orders.services import OrderCreationService, OrderQueryService, TicketingDispatchService
from apps.servicing.models import FareRuleProfile, FeeMode, ServiceRecord, ServiceStatus, ServiceType
from apps.servicing.serializers import ServiceRecordSerializer
from apps.supply.models import CabinClass, FlightInstance, Route
from core.metrics import observe_business_operation, record_business_event

_MONEY_ZERO = Decimal("0.00")
_MONEY_QUANT = Decimal("0.01")
_SERVICE_NO_PREFIX = "SRV"


class FareRuleResolverService:
    DEFAULTS: dict[str, dict[str, Any]] = {
        CabinClass.ECONOMY: {
            "code": "ECO_STD",
            "name": "Economy Standard",
            "currency": "CNY",
            "refund_allowed": True,
            "ancillary_refundable": False,
            "refund_fee_mode": FeeMode.PERCENTAGE,
            "refund_fee_rate_before_48h": Decimal("0.1500"),
            "refund_fee_rate_within_48h": Decimal("0.3000"),
            "refund_flat_fee_before_48h": Decimal("0.00"),
            "refund_flat_fee_within_48h": Decimal("0.00"),
            "change_allowed": True,
            "allow_same_cabin_only": False,
            "change_fee_mode": FeeMode.FLAT,
            "change_fee_before_24h": Decimal("120.00"),
            "change_fee_within_24h": Decimal("220.00"),
            "change_fee_rate_before_24h": Decimal("0.0000"),
            "change_fee_rate_within_24h": Decimal("0.0000"),
            "no_show_refund_allowed": False,
            "no_show_change_allowed": False,
            "no_show_refund_fee_rate": Decimal("1.0000"),
            "no_show_change_fee": Decimal("500.00"),
            "notes": "Baseline economy rule profile used when no route override exists.",
        },
        CabinClass.PREMIUM_ECONOMY: {
            "code": "PE_STD",
            "name": "Premium Economy Standard",
            "currency": "CNY",
            "refund_allowed": True,
            "ancillary_refundable": False,
            "refund_fee_mode": FeeMode.PERCENTAGE,
            "refund_fee_rate_before_48h": Decimal("0.1000"),
            "refund_fee_rate_within_48h": Decimal("0.1800"),
            "refund_flat_fee_before_48h": Decimal("0.00"),
            "refund_flat_fee_within_48h": Decimal("0.00"),
            "change_allowed": True,
            "allow_same_cabin_only": False,
            "change_fee_mode": FeeMode.FLAT,
            "change_fee_before_24h": Decimal("80.00"),
            "change_fee_within_24h": Decimal("150.00"),
            "change_fee_rate_before_24h": Decimal("0.0000"),
            "change_fee_rate_within_24h": Decimal("0.0000"),
            "no_show_refund_allowed": False,
            "no_show_change_allowed": True,
            "no_show_refund_fee_rate": Decimal("1.0000"),
            "no_show_change_fee": Decimal("300.00"),
            "notes": "Premium economy keeps partial flexibility while still protecting revenue.",
        },
        CabinClass.BUSINESS: {
            "code": "BUS_FLEX",
            "name": "Business Flex",
            "currency": "CNY",
            "refund_allowed": True,
            "ancillary_refundable": True,
            "refund_fee_mode": FeeMode.PERCENTAGE,
            "refund_fee_rate_before_48h": Decimal("0.0800"),
            "refund_fee_rate_within_48h": Decimal("0.1200"),
            "refund_flat_fee_before_48h": Decimal("0.00"),
            "refund_flat_fee_within_48h": Decimal("0.00"),
            "change_allowed": True,
            "allow_same_cabin_only": False,
            "change_fee_mode": FeeMode.FLAT,
            "change_fee_before_24h": Decimal("0.00"),
            "change_fee_within_24h": Decimal("80.00"),
            "change_fee_rate_before_24h": Decimal("0.0000"),
            "change_fee_rate_within_24h": Decimal("0.0000"),
            "no_show_refund_allowed": False,
            "no_show_change_allowed": True,
            "no_show_refund_fee_rate": Decimal("0.4000"),
            "no_show_change_fee": Decimal("200.00"),
            "notes": "Business fare family with lighter change/refund penalties.",
        },
        CabinClass.FIRST: {
            "code": "FST_FLEX",
            "name": "First Flex",
            "currency": "CNY",
            "refund_allowed": True,
            "ancillary_refundable": True,
            "refund_fee_mode": FeeMode.PERCENTAGE,
            "refund_fee_rate_before_48h": Decimal("0.0500"),
            "refund_fee_rate_within_48h": Decimal("0.1000"),
            "refund_flat_fee_before_48h": Decimal("0.00"),
            "refund_flat_fee_within_48h": Decimal("0.00"),
            "change_allowed": True,
            "allow_same_cabin_only": False,
            "change_fee_mode": FeeMode.FLAT,
            "change_fee_before_24h": Decimal("0.00"),
            "change_fee_within_24h": Decimal("50.00"),
            "change_fee_rate_before_24h": Decimal("0.0000"),
            "change_fee_rate_within_24h": Decimal("0.0000"),
            "no_show_refund_allowed": False,
            "no_show_change_allowed": True,
            "no_show_refund_fee_rate": Decimal("0.3000"),
            "no_show_change_fee": Decimal("150.00"),
            "notes": "First class keeps the highest flexibility in the v1 ruleset.",
        },
    }

    @classmethod
    def snapshot_for_offer(cls, *, flight_instance: FlightInstance, cabin_class: str) -> dict[str, Any]:
        profile = cls._resolve_profile(route=flight_instance.flight.route, cabin_class=cabin_class)
        return cls._snapshot_from_profile(profile=profile, flight_instance=flight_instance, cabin_class=cabin_class)

    @classmethod
    def snapshot_for_order(cls, order: Order) -> dict[str, Any]:
        snapshot = order.fare_rules_snapshot or {}
        if isinstance(snapshot, dict) and snapshot.get("version") == "fare_rule_v1":
            return snapshot
        return cls.snapshot_for_offer(flight_instance=order.flight_instance, cabin_class=order.cabin_class)

    @classmethod
    def _resolve_profile(cls, *, route: Route, cabin_class: str) -> FareRuleProfile | None:
        specific = (
            FareRuleProfile.objects.filter(active=True, route=route, cabin_class=cabin_class)
            .order_by("-priority", "id")
            .first()
        )
        if specific is not None:
            return specific
        return (
            FareRuleProfile.objects.filter(active=True, route__isnull=True, cabin_class=cabin_class)
            .order_by("-priority", "id")
            .first()
        )

    @classmethod
    def _snapshot_from_profile(
        cls,
        *,
        profile: FareRuleProfile | None,
        flight_instance: FlightInstance,
        cabin_class: str,
    ) -> dict[str, Any]:
        if profile is not None:
            data = {
                "profile_id": profile.id,
                "profile_code": profile.code,
                "profile_name": profile.name,
                "currency": profile.currency,
                "refund_allowed": profile.refund_allowed,
                "ancillary_refundable": profile.ancillary_refundable,
                "refund_fee_mode": profile.refund_fee_mode,
                "refund_fee_rate_before_48h": Decimal(str(profile.refund_fee_rate_before_48h)),
                "refund_fee_rate_within_48h": Decimal(str(profile.refund_fee_rate_within_48h)),
                "refund_flat_fee_before_48h": Decimal(str(profile.refund_flat_fee_before_48h)),
                "refund_flat_fee_within_48h": Decimal(str(profile.refund_flat_fee_within_48h)),
                "change_allowed": profile.change_allowed,
                "allow_same_cabin_only": profile.allow_same_cabin_only,
                "change_fee_mode": profile.change_fee_mode,
                "change_fee_before_24h": Decimal(str(profile.change_fee_before_24h)),
                "change_fee_within_24h": Decimal(str(profile.change_fee_within_24h)),
                "change_fee_rate_before_24h": Decimal(str(profile.change_fee_rate_before_24h)),
                "change_fee_rate_within_24h": Decimal(str(profile.change_fee_rate_within_24h)),
                "no_show_refund_allowed": profile.no_show_refund_allowed,
                "no_show_change_allowed": profile.no_show_change_allowed,
                "no_show_refund_fee_rate": Decimal(str(profile.no_show_refund_fee_rate)),
                "no_show_change_fee": Decimal(str(profile.no_show_change_fee)),
                "notes": profile.notes,
                "source": "route_override" if profile.route_id else "global_profile",
                "route_scope": str(profile.route) if profile.route_id else "GLOBAL",
            }
        else:
            default = dict(cls.DEFAULTS[cabin_class])
            data = {
                **default,
                "profile_id": None,
                "profile_code": default["code"],
                "profile_name": default["name"],
                "source": "built_in_default",
                "route_scope": "GLOBAL",
            }

        refund = {
            "allowed": bool(data["refund_allowed"]),
            "ancillary_refundable": bool(data["ancillary_refundable"]),
            "basis": "BASE_FARE",
            "before_48h": {
                "mode": data["refund_fee_mode"],
                "rate": _decimal_str(data["refund_fee_rate_before_48h"]),
                "flat_fee_per_passenger": _money_str(data["refund_flat_fee_before_48h"]),
            },
            "within_48h": {
                "mode": data["refund_fee_mode"],
                "rate": _decimal_str(data["refund_fee_rate_within_48h"]),
                "flat_fee_per_passenger": _money_str(data["refund_flat_fee_within_48h"]),
            },
        }
        change = {
            "allowed": bool(data["change_allowed"]),
            "allow_same_cabin_only": bool(data["allow_same_cabin_only"]),
            "basis": "BASE_FARE",
            "before_24h": {
                "mode": data["change_fee_mode"],
                "rate": _decimal_str(data["change_fee_rate_before_24h"]),
                "flat_fee_per_passenger": _money_str(data["change_fee_before_24h"]),
            },
            "within_24h": {
                "mode": data["change_fee_mode"],
                "rate": _decimal_str(data["change_fee_rate_within_24h"]),
                "flat_fee_per_passenger": _money_str(data["change_fee_within_24h"]),
            },
        }
        no_show = {
            "refund_allowed": bool(data["no_show_refund_allowed"]),
            "change_allowed": bool(data["no_show_change_allowed"]),
            "refund_fee_rate": _decimal_str(data["no_show_refund_fee_rate"]),
            "change_flat_fee_per_passenger": _money_str(data["no_show_change_fee"]),
        }
        return {
            "version": "fare_rule_v1",
            "profile_id": data["profile_id"],
            "profile_code": data["profile_code"],
            "profile_name": data["profile_name"],
            "source": data["source"],
            "route_scope": data["route_scope"],
            "currency": data["currency"],
            "cabin_class": cabin_class,
            "flight_context": {
                "flight_instance_id": flight_instance.id,
                "route": str(flight_instance.flight.route),
                "departure_date": flight_instance.departure_date.isoformat(),
            },
            "refund": refund,
            "change": change,
            "no_show": no_show,
            "notes": data.get("notes") or "",
            "display_rules": cls._display_rules(cabin_class=cabin_class, refund=refund, change=change, no_show=no_show),
        }

    @staticmethod
    def _display_rules(*, cabin_class: str, refund: dict[str, Any], change: dict[str, Any], no_show: dict[str, Any]) -> list[dict[str, str]]:
        refund_before = refund["before_48h"]
        refund_within = refund["within_48h"]
        change_before = change["before_24h"]
        change_within = change["within_24h"]
        return [
            {
                "code": "REFUND",
                "label": "退票",
                "rule": (
                    f"起飞前48小时外退票，按票面价收取 {refund_before['rate']} 比例或 {refund_before['flat_fee_per_passenger']} /人手续费；"
                    f"48小时内改为 {refund_within['rate']} 比例或 {refund_within['flat_fee_per_passenger']} /人。"
                ),
            },
            {
                "code": "CHANGE",
                "label": "改签",
                "rule": (
                    f"起飞前24小时外改签按 {change_before['rate']} 比例或 {change_before['flat_fee_per_passenger']} /人收取手续费；"
                    f"24小时内按 {change_within['rate']} 比例或 {change_within['flat_fee_per_passenger']} /人。"
                ),
            },
            {
                "code": "NO_SHOW",
                "label": "误机/No-show",
                "rule": (
                    f"No-show 退票允许={_bool_cn(no_show['refund_allowed'])}，改签允许={_bool_cn(no_show['change_allowed'])}，"
                    f"若允许退票则额外按 {no_show['refund_fee_rate']} 比例处理。"
                ),
            },
            {
                "code": "CABIN",
                "label": "舱位说明",
                "rule": f"当前规则快照按 {cabin_class} 舱位计算，并会随 Order 固化保存。",
            },
        ]


class ServiceRecordService:
    @staticmethod
    def serialize(record: ServiceRecord) -> dict[str, Any]:
        return ServiceRecordSerializer(record).data

    @staticmethod
    def generate_service_no() -> str:
        return f"{_SERVICE_NO_PREFIX}{timezone.now().strftime('%Y%m%d%H%M%S')}{secrets.token_hex(3).upper()}"


class RefundService:
    @classmethod
    def quote(cls, *, order: Order, passenger_ids: list[int] | None = None) -> dict[str, Any]:
        with observe_business_operation("refund_quote"):
            active_tickets = cls._active_tickets(order=order)
            selected_tickets = cls._select_tickets(order=order, active_tickets=active_tickets, passenger_ids=passenger_ids)
            rules = FareRuleResolverService.snapshot_for_order(order)
            days_to_departure = cls._days_to_departure(order)
            if days_to_departure < 0 and not bool((rules.get("no_show") or {}).get("refund_allowed")):
                record_business_event(event="refund_quote", result="no_show_not_allowed")
                raise ValidationError("no-show refund is not allowed by fare rules")
            if days_to_departure >= 0 and not bool((rules.get("refund") or {}).get("allowed")):
                record_business_event(event="refund_quote", result="refund_not_allowed")
                raise ValidationError("refund is not allowed by fare rules")

            original_seated = int((order.request_snapshot or {}).get("seated_travelers") or order.passengers.count() or len(active_tickets) or 1)
            ratio = Decimal(len(selected_tickets)) / Decimal(max(original_seated, 1))
            selected_total = _money(order.total_amount * ratio)
            pricing = order.pricing_snapshot or {}
            base_total = _decimal(pricing.get("fare_subtotal") or pricing.get("base_fare_total") or order.total_amount)
            ancillary_total = _decimal(pricing.get("ancillary_subtotal") or "0")
            base_selected = _money(base_total * ratio)
            ancillary_selected = _money(ancillary_total * ratio)

            penalty = cls._refund_penalty(
                rules=rules,
                days_to_departure=days_to_departure,
                base_selected=base_selected,
                passenger_count=len(selected_tickets),
            )
            ancillary_nonrefundable = _MONEY_ZERO if bool((rules.get("refund") or {}).get("ancillary_refundable")) else ancillary_selected
            refundable_amount = _money(max(selected_total - penalty - ancillary_nonrefundable, _MONEY_ZERO))
            record_business_event(event="refund_quote", result="success")
            return {
                "service_type": ServiceType.REFUND,
                "order_no": order.order_no,
                "currency": order.currency,
                "days_to_departure": days_to_departure,
                "selected_passengers": [
                    {"order_passenger_id": ticket.order_passenger_id, "name": ticket.order_passenger.name, "ticket_number": ticket.ticket_number}
                    for ticket in selected_tickets
                ],
                "fare_rules_snapshot": rules,
                "breakdown": {
                    "selected_total_amount": _money_str(selected_total),
                    "selected_base_fare": _money_str(base_selected),
                    "selected_ancillary_total": _money_str(ancillary_selected),
                    "penalty_amount": _money_str(penalty),
                    "nonrefundable_ancillary_amount": _money_str(ancillary_nonrefundable),
                    "refundable_amount": _money_str(refundable_amount),
                },
                "warnings": [
                    "当前版本退票退款仅做内部 mock，不调用真实支付退款通道。",
                ],
            }

    @classmethod
    def submit(
        cls,
        *,
        member: Member,
        order_no: str,
        passenger_ids: list[int] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        with observe_business_operation("refund_submit"):
            if idempotency_key:
                existing = ServiceRecord.objects.select_related("order", "target_order").filter(
                    member=member,
                    service_type=ServiceType.REFUND,
                    idempotency_key=idempotency_key,
                ).first()
                if existing is not None:
                    record_business_event(event="refund_submit", result="idempotent_replay")
                    return {
                        "service": ServiceRecordService.serialize(existing),
                        "order": OrderQueryService.serialize(OrderQueryService.get_for_member(member=member, order_no=existing.order.order_no)),
                        "created": False,
                        "idempotent_replay": True,
                    }

            with transaction.atomic():
                order = Order.objects.select_for_update().get(member=member, order_no=order_no)
                if order.status not in {OrderStatus.TICKETED, OrderStatus.PARTIALLY_REFUNDED}:
                    record_business_event(event="refund_submit", result="invalid_order_status")
                    raise ValidationError(f"order status {order.status} cannot be refunded in v1 servicing flow")

                active_tickets = list(
                    OrderTicket.objects.select_for_update()
                    .select_related("order_passenger")
                    .filter(order=order, status=TicketStatus.ISSUED)
                    .order_by("order_passenger__sequence_no", "id")
                )
                selected_tickets = cls._select_tickets(order=order, active_tickets=active_tickets, passenger_ids=passenger_ids)
                JourneyOrderGuardService.ensure_not_checked_in(
                    order=order,
                    passenger_ids=[ticket.order_passenger_id for ticket in selected_tickets],
                )
                quote = cls.quote(order=order, passenger_ids=[ticket.order_passenger_id for ticket in selected_tickets])
                released = InventoryHoldService.release_confirmed_inventory(
                    flight_instance_id=order.flight_instance_id,
                    cabin_class=order.cabin_class,
                    quantity=len(selected_tickets),
                )

                ticket_ids = [ticket.id for ticket in selected_tickets]
                selected_order_passenger_ids = [ticket.order_passenger_id for ticket in selected_tickets]
                OrderTicket.objects.filter(id__in=ticket_ids).update(status=TicketStatus.REFUNDED)
                seat_release = JourneySeatService.release_assignments_for_passengers(
                    order=order,
                    order_passenger_ids=selected_order_passenger_ids,
                    reason="released by refund servicing",
                )
                baggage_void = JourneyBaggageService.void_purchases_for_passengers(
                    order=order,
                    order_passenger_ids=selected_order_passenger_ids,
                    reason="voided by refund servicing",
                )

                remaining_active = OrderTicket.objects.filter(order=order, status=TicketStatus.ISSUED).count()
                order.status = OrderStatus.REFUNDED if remaining_active == 0 else OrderStatus.PARTIALLY_REFUNDED
                order.last_error = ""
                order.save(update_fields=["status", "last_error", "updated_at"])

                record = ServiceRecord.objects.create(
                    member=member,
                    order=order,
                    service_no=ServiceRecordService.generate_service_no(),
                    service_type=ServiceType.REFUND,
                    status=ServiceStatus.COMPLETED,
                    currency=order.currency,
                    idempotency_key=idempotency_key,
                    passenger_count=len(selected_tickets),
                    fee_amount=_decimal(quote["breakdown"]["penalty_amount"]),
                    fare_difference_amount=_MONEY_ZERO,
                    additional_collection_amount=_MONEY_ZERO,
                    refund_amount=_decimal(quote["breakdown"]["refundable_amount"]),
                    quote_payload=quote,
                    request_payload={"passenger_ids": [ticket.order_passenger_id for ticket in selected_tickets]},
                    result_payload={
                        "inventory_release": released,
                        "ticket_ids": ticket_ids,
                        "seat_release": seat_release,
                        "baggage_void": baggage_void,
                    },
                    completed_at=timezone.now(),
                )

            order = OrderQueryService.get_for_member(member=member, order_no=order_no)
            record_business_event(event="refund_submit", result="success")
            return {
                "service": ServiceRecordService.serialize(record),
                "order": OrderQueryService.serialize(order),
                "created": True,
                "idempotent_replay": False,
            }

    @staticmethod
    def _active_tickets(*, order: Order) -> list[OrderTicket]:
        tickets = list(
            order.tickets.select_related("order_passenger").filter(status=TicketStatus.ISSUED).order_by("order_passenger__sequence_no", "id")
        )
        if not tickets:
            raise ValidationError("no active issued tickets remain on this order")
        return tickets

    @staticmethod
    def _select_tickets(*, order: Order, active_tickets: list[OrderTicket], passenger_ids: list[int] | None) -> list[OrderTicket]:
        if not passenger_ids:
            return active_tickets
        selected = [ticket for ticket in active_tickets if ticket.order_passenger_id in set(passenger_ids)]
        if not selected:
            raise ValidationError("none of the selected passenger_ids map to active issued tickets")
        return selected

    @staticmethod
    def _days_to_departure(order: Order) -> int:
        return (order.flight_instance.departure_date - timezone.localdate()).days

    @staticmethod
    def _refund_penalty(*, rules: dict[str, Any], days_to_departure: int, base_selected: Decimal, passenger_count: int) -> Decimal:
        if days_to_departure < 0:
            no_show = rules.get("no_show") or {}
            return _money(base_selected * _decimal(no_show.get("refund_fee_rate") or "1.0"))
        refund = rules.get("refund") or {}
        bucket = refund.get("before_48h") if days_to_departure >= 2 else refund.get("within_48h")
        mode = (bucket or {}).get("mode") or FeeMode.PERCENTAGE
        rate = _decimal((bucket or {}).get("rate") or "0")
        flat_fee = _decimal((bucket or {}).get("flat_fee_per_passenger") or "0")
        penalty = flat_fee * Decimal(passenger_count)
        if mode == FeeMode.PERCENTAGE:
            penalty += base_selected * rate
        return _money(penalty)


class ChangeService:
    @classmethod
    def quote(cls, *, order: Order, new_offer_id: str) -> dict[str, Any]:
        with observe_business_operation("change_quote"):
            target_offer = OfferQuoteService.get_offer(new_offer_id)
            return cls.quote_from_target_payload(order=order, target_payload=target_offer)

    @classmethod
    def quote_from_target_payload(cls, *, order: Order, target_payload: dict[str, Any]) -> dict[str, Any]:
        if order.status != OrderStatus.TICKETED:
            record_business_event(event="change_quote", result="invalid_order_status")
            raise ValidationError(f"order status {order.status} cannot be changed in v1 servicing flow")
        active_tickets = RefundService._active_tickets(order=order)
        JourneyOrderGuardService.ensure_not_checked_in(
            order=order,
            passenger_ids=[ticket.order_passenger_id for ticket in active_tickets],
        )
        rules = FareRuleResolverService.snapshot_for_order(order)
        days_to_departure = RefundService._days_to_departure(order)
        if days_to_departure < 0 and not bool((rules.get("no_show") or {}).get("change_allowed")):
            record_business_event(event="change_quote", result="no_show_not_allowed")
            raise ValidationError("no-show change is not allowed by fare rules")
        if days_to_departure >= 0 and not bool((rules.get("change") or {}).get("allowed")):
            record_business_event(event="change_quote", result="change_not_allowed")
            raise ValidationError("change is not allowed by fare rules")

        target_request = dict(target_payload.get("request") or {})
        target_seated = int(target_request.get("seated_travelers") or 0)
        if target_seated != len(active_tickets):
            record_business_event(event="change_quote", result="traveler_count_mismatch")
            raise ValidationError("target offer traveler count does not match active ticket count")
        if bool((rules.get("change") or {}).get("allow_same_cabin_only")) and target_request.get("cabin_class") != order.cabin_class:
            record_business_event(event="change_quote", result="same_cabin_only")
            raise ValidationError("fare rules only allow change within the same cabin class")

        current_total = _decimal(order.total_amount)
        target_total = _decimal(_extract_target_pricing(target_payload)["grand_total"])
        current_base_fare = _decimal((order.pricing_snapshot or {}).get("fare_subtotal") or current_total)
        change_fee = cls._change_fee(
            rules=rules,
            days_to_departure=days_to_departure,
            current_base_fare=current_base_fare,
            passenger_count=len(active_tickets),
        )
        fare_difference = _money(target_total - current_total)
        net_settlement = _money(fare_difference + change_fee)
        additional_collection_amount = _money(max(net_settlement, _MONEY_ZERO))
        residual_refund_amount = _money(max(-net_settlement, _MONEY_ZERO))
        target_flight = dict(target_payload.get("flight") or {})
        record_business_event(event="change_quote", result="success")
        return {
            "service_type": ServiceType.CHANGE,
            "order_no": order.order_no,
            "currency": order.currency,
            "days_to_departure": days_to_departure,
            "source_order": OrderDetailSerializer(order).data,
            "target": {
                "offer_id": target_payload.get("offer_id"),
                "hold_id": target_payload.get("hold_id"),
                "flight": target_flight,
                "request": target_request,
                "pricing_snapshot": _extract_target_pricing(target_payload),
                "fare_rules_snapshot": target_payload.get("fare_rules_snapshot") or {},
            },
            "fare_rules_snapshot": rules,
            "breakdown": {
                "current_total_amount": _money_str(current_total),
                "target_total_amount": _money_str(target_total),
                "fare_difference_amount": _money_str(fare_difference),
                "change_fee_amount": _money_str(change_fee),
                "additional_collection_amount": _money_str(additional_collection_amount),
                "residual_refund_amount": _money_str(residual_refund_amount),
            },
            "warnings": [
                "当前版本改签提交会直接按 mock 结算并生成新的衍生订单，不接真实支付网关。",
                "当前版本仅支持整单改签，不支持部分乘机人拆分改签。",
            ],
        }

    @classmethod
    def submit(
        cls,
        *,
        member: Member,
        order_no: str,
        new_hold_id: str,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        with observe_business_operation("change_submit"):
            if idempotency_key:
                existing = ServiceRecord.objects.select_related("order", "target_order").filter(
                    member=member,
                    service_type=ServiceType.CHANGE,
                    idempotency_key=idempotency_key,
                ).first()
                if existing is not None:
                    order = OrderQueryService.get_for_member(member=member, order_no=existing.order.order_no)
                    target_order = None
                    if existing.target_order_id:
                        target_order = OrderQueryService.serialize(
                            OrderQueryService.base_queryset().get(id=existing.target_order_id)
                        )
                    record_business_event(event="change_submit", result="idempotent_replay")
                    return {
                        "service": ServiceRecordService.serialize(existing),
                        "order": OrderQueryService.serialize(order),
                        "target_order": target_order,
                        "created": False,
                        "idempotent_replay": True,
                    }

            hold_payload = InventoryHoldService.get_hold(new_hold_id)
            hold_member_id = (hold_payload.get("member") or {}).get("id")
            if hold_member_id and int(hold_member_id) != int(member.id):
                record_business_event(event="change_submit", result="hold_owner_mismatch")
                raise ValidationError("target hold does not belong to the current member")

            with transaction.atomic():
                order = (
                    Order.objects.select_for_update()
                    .select_related("member", "flight_instance")
                    .prefetch_related("passengers", "tickets")
                    .get(member=member, order_no=order_no)
                )
                quote = cls.quote_from_target_payload(order=order, target_payload=hold_payload)
                active_tickets = list(
                    OrderTicket.objects.select_for_update()
                    .select_related("order_passenger")
                    .filter(order=order, status=TicketStatus.ISSUED)
                    .order_by("order_passenger__sequence_no", "id")
                )
                if len(active_tickets) != order.passengers.count():
                    record_business_event(event="change_submit", result="partial_change_not_supported")
                    raise ValidationError("current v1 change flow only supports full-order changes")
                JourneyOrderGuardService.ensure_not_checked_in(
                    order=order,
                    passenger_ids=[ticket.order_passenger_id for ticket in active_tickets],
                )

                confirm_result = InventoryHoldService.confirm_hold(new_hold_id)
                now = timezone.now()
                target_pricing = quote["target"]["pricing_snapshot"]
                target_flight = quote["target"]["flight"]
                target_request = quote["target"]["request"]
                new_order = Order.objects.create(
                    member=member,
                    source_order=order,
                    order_no=OrderCreationService._generate_order_no(),
                    hold_id=new_hold_id,
                    offer_id=str(hold_payload.get("offer_id") or ""),
                    flight_instance_id=int(target_flight["flight_instance_id"]),
                    cabin_class=str(target_request["cabin_class"]),
                    status=OrderStatus.PAID,
                    currency=order.currency,
                    total_amount=_decimal(target_pricing["grand_total"]),
                    pricing_snapshot=target_pricing,
                    fare_rules_snapshot=hold_payload.get("fare_rules_snapshot") or {},
                    request_snapshot=target_request,
                    flight_snapshot=target_flight,
                    contact_name=order.contact_name,
                    contact_mobile=order.contact_mobile,
                    hold_expires_at=_parse_iso_datetime(hold_payload.get("expires_at")),
                    payment_succeeded_at=now,
                    inventory_confirmed_at=now,
                )
                OrderPassenger.objects.bulk_create(
                    [
                        OrderPassenger(
                            order=new_order,
                            member_passenger=passenger.member_passenger,
                            sequence_no=passenger.sequence_no,
                            name=passenger.name,
                            id_card=passenger.id_card,
                            passenger_type=passenger.passenger_type,
                        )
                        for passenger in order.passengers.all().order_by("sequence_no", "id")
                    ]
                )

                old_release = InventoryHoldService.release_confirmed_inventory(
                    flight_instance_id=order.flight_instance_id,
                    cabin_class=order.cabin_class,
                    quantity=len(active_tickets),
                )
                source_order_passenger_ids = [ticket.order_passenger_id for ticket in active_tickets]
                seat_release = JourneySeatService.release_assignments_for_passengers(
                    order=order,
                    order_passenger_ids=source_order_passenger_ids,
                    reason="released by exchange servicing",
                )
                baggage_void = JourneyBaggageService.void_purchases_for_passengers(
                    order=order,
                    order_passenger_ids=source_order_passenger_ids,
                    reason="voided by exchange servicing",
                )
                OrderTicket.objects.filter(id__in=[ticket.id for ticket in active_tickets]).update(status=TicketStatus.EXCHANGED)
                order.status = OrderStatus.EXCHANGED
                order.last_error = ""
                order.save(update_fields=["status", "last_error", "updated_at"])

                record = ServiceRecord.objects.create(
                    member=member,
                    order=order,
                    target_order=new_order,
                    service_no=ServiceRecordService.generate_service_no(),
                    service_type=ServiceType.CHANGE,
                    status=ServiceStatus.COMPLETED,
                    currency=order.currency,
                    idempotency_key=idempotency_key,
                    passenger_count=len(active_tickets),
                    fee_amount=_decimal(quote["breakdown"]["change_fee_amount"]),
                    fare_difference_amount=_decimal(quote["breakdown"]["fare_difference_amount"]),
                    additional_collection_amount=_decimal(quote["breakdown"]["additional_collection_amount"]),
                    refund_amount=_decimal(quote["breakdown"]["residual_refund_amount"]),
                    quote_payload=quote,
                    request_payload={"new_hold_id": new_hold_id},
                    result_payload={
                        "new_inventory_confirm": confirm_result,
                        "old_inventory_release": old_release,
                        "seat_release": seat_release,
                        "baggage_void": baggage_void,
                        "new_order_no": new_order.order_no,
                    },
                    completed_at=now,
                )
                transaction.on_commit(lambda: TicketingDispatchService.dispatch(new_order.id))

            source_order = OrderQueryService.get_for_member(member=member, order_no=order_no)
            target_order = OrderQueryService.base_queryset().get(id=new_order.id)
            record_business_event(event="change_submit", result="success")
            return {
                "service": ServiceRecordService.serialize(record),
                "order": OrderQueryService.serialize(source_order),
                "target_order": OrderQueryService.serialize(target_order),
                "created": True,
                "idempotent_replay": False,
            }

    @staticmethod
    def _change_fee(*, rules: dict[str, Any], days_to_departure: int, current_base_fare: Decimal, passenger_count: int) -> Decimal:
        if days_to_departure < 0:
            no_show = rules.get("no_show") or {}
            return _money(_decimal(no_show.get("change_flat_fee_per_passenger") or "0") * Decimal(passenger_count))
        change = rules.get("change") or {}
        bucket = change.get("before_24h") if days_to_departure >= 1 else change.get("within_24h")
        mode = (bucket or {}).get("mode") or FeeMode.FLAT
        rate = _decimal((bucket or {}).get("rate") or "0")
        flat_fee = _decimal((bucket or {}).get("flat_fee_per_passenger") or "0")
        fee = flat_fee * Decimal(passenger_count)
        if mode == FeeMode.PERCENTAGE:
            fee += current_base_fare * rate
        return _money(fee)


class ServiceQueryService:
    @classmethod
    def list_for_order(cls, *, member: Member, order_no: str) -> list[dict[str, Any]]:
        order = OrderQueryService.get_for_member(member=member, order_no=order_no)
        records = ServiceRecord.objects.select_related("order", "target_order").filter(order=order).order_by("-created_at")
        return [ServiceRecordService.serialize(record) for record in records]


def _extract_target_pricing(target_payload: dict[str, Any]) -> dict[str, Any]:
    if "pricing" in target_payload:
        pricing = target_payload["pricing"]
        return {
            "grand_total": pricing["grand_total"],
            "fare_subtotal": pricing["fare_subtotal"],
            "tax_subtotal": pricing["tax_subtotal"],
            "fee_subtotal": pricing["fee_subtotal"],
            "ancillary_subtotal": pricing["ancillary_subtotal"],
        }
    pricing = target_payload.get("pricing_snapshot") or {}
    return {
        "grand_total": pricing["grand_total"],
        "fare_subtotal": pricing.get("fare_subtotal") or pricing.get("base_fare_total") or pricing["grand_total"],
        "tax_subtotal": pricing.get("tax_subtotal") or "0.00",
        "fee_subtotal": pricing.get("fee_subtotal") or "0.00",
        "ancillary_subtotal": pricing.get("ancillary_subtotal") or "0.00",
    }


def _parse_iso_datetime(value: Any):
    if not value:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value))
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def _decimal(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value))


def _money(value: Decimal | Any) -> Decimal:
    return _decimal(value).quantize(_MONEY_QUANT, rounding=ROUND_HALF_UP)


def _decimal_str(value: Decimal | Any) -> str:
    return f"{_decimal(value):.4f}"


def _money_str(value: Decimal | Any) -> str:
    return f"{_money(value):.2f}"


def _bool_cn(value: Any) -> str:
    return "是" if bool(value) else "否"
