from __future__ import annotations

import secrets
import string
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Iterable
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.journey.models import (
    BaggagePurchase,
    BaggagePurchaseStatus,
    CheckinRecord,
    CheckinStatus,
    SeatAssignment,
    SeatAssignmentSource,
    SeatAssignmentStatus,
)
from apps.journey.serializers import BaggagePurchaseSerializer, CheckinRecordSerializer, SeatAssignmentSerializer
from apps.orders.models import Order, OrderPassenger, OrderStatus, OrderTicket, TicketStatus
from apps.orders.services import OrderQueryService
from apps.supply.models import CabinClass, SeatLayout, SeatType
from core.metrics import observe_business_operation, record_business_event


_MONEY_ZERO = Decimal("0.00")
_BOARDING_PASS_ALPHABET = string.ascii_uppercase + string.digits


@dataclass(slots=True)
class CheckinWindow:
    opens_at: datetime
    closes_at: datetime
    departure_at: datetime
    status: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "opens_at": self.opens_at.isoformat(),
            "closes_at": self.closes_at.isoformat(),
            "departure_at": self.departure_at.isoformat(),
            "status": self.status,
            "remaining_open_seconds": max(0, int((self.opens_at - timezone.now()).total_seconds())),
            "remaining_close_seconds": max(0, int((self.closes_at - timezone.now()).total_seconds())),
        }


class JourneyOrderGuardService:
    ALLOWED_ORDER_STATUSES = {OrderStatus.TICKETED, OrderStatus.PARTIALLY_REFUNDED}

    @classmethod
    def ensure_order_journey_eligible(cls, order: Order) -> None:
        if order.status not in cls.ALLOWED_ORDER_STATUSES:
            raise ValidationError(f"order status {order.status} does not allow journey operations")

    @classmethod
    def active_tickets_for_order(
        cls,
        *,
        order: Order,
        passenger_ids: Iterable[int] | None = None,
        for_update: bool = False,
    ) -> list[OrderTicket]:
        cls.ensure_order_journey_eligible(order)
        queryset = OrderTicket.objects.select_related("order_passenger").filter(order=order, status=TicketStatus.ISSUED)
        if passenger_ids:
            queryset = queryset.filter(order_passenger_id__in=list(passenger_ids))
        queryset = queryset.order_by("order_passenger__sequence_no", "id")
        if for_update:
            queryset = queryset.select_for_update()
        tickets = list(queryset)
        if passenger_ids:
            requested = set(int(item) for item in passenger_ids)
            found = {ticket.order_passenger_id for ticket in tickets}
            missing = requested - found
            if missing:
                raise ValidationError(f"some order passengers are not active journey passengers: {sorted(missing)}")
        return tickets

    @staticmethod
    def active_assignment_for_ticket(*, ticket: OrderTicket, for_update: bool = False) -> SeatAssignment | None:
        queryset = SeatAssignment.objects.select_related("seat_layout").filter(
            order_ticket=ticket,
            status=SeatAssignmentStatus.ACTIVE,
        )
        if for_update:
            queryset = queryset.select_for_update()
        return queryset.first()

    @staticmethod
    def active_baggage_for_passenger(*, order: Order, order_passenger_id: int):
        return BaggagePurchase.objects.filter(
            order=order,
            order_passenger_id=order_passenger_id,
            status=BaggagePurchaseStatus.PURCHASED,
        ).order_by("purchased_at", "id")

    @staticmethod
    def active_checkins_for_order(*, order: Order, passenger_ids: Iterable[int] | None = None):
        queryset = CheckinRecord.objects.select_related("order_passenger", "seat_assignment", "seat_assignment__seat_layout").filter(
            order=order,
            status=CheckinStatus.CHECKED_IN,
        )
        if passenger_ids:
            queryset = queryset.filter(order_passenger_id__in=list(passenger_ids))
        return queryset.order_by("order_passenger__sequence_no", "id")

    @classmethod
    def ensure_not_checked_in(cls, *, order: Order, passenger_ids: Iterable[int] | None = None) -> None:
        checked_in = list(cls.active_checkins_for_order(order=order, passenger_ids=passenger_ids))
        if checked_in:
            names = ", ".join(record.order_passenger.name for record in checked_in)
            raise ValidationError(f"checked-in passengers cannot continue servicing: {names}")


class JourneySeatPricingService:
    SEAT_PRICE_MATRIX: dict[str, dict[str, Decimal]] = {
        SeatType.STANDARD: {
            CabinClass.ECONOMY: Decimal("0.00"),
            CabinClass.PREMIUM_ECONOMY: Decimal("0.00"),
            CabinClass.BUSINESS: Decimal("0.00"),
            CabinClass.FIRST: Decimal("0.00"),
        },
        SeatType.EXTRA_LEGROOM: {
            CabinClass.ECONOMY: Decimal("120.00"),
            CabinClass.PREMIUM_ECONOMY: Decimal("80.00"),
            CabinClass.BUSINESS: Decimal("0.00"),
            CabinClass.FIRST: Decimal("0.00"),
        },
        SeatType.EXIT_ROW: {
            CabinClass.ECONOMY: Decimal("100.00"),
            CabinClass.PREMIUM_ECONOMY: Decimal("70.00"),
            CabinClass.BUSINESS: Decimal("0.00"),
            CabinClass.FIRST: Decimal("0.00"),
        },
        SeatType.BULKHEAD: {
            CabinClass.ECONOMY: Decimal("60.00"),
            CabinClass.PREMIUM_ECONOMY: Decimal("40.00"),
            CabinClass.BUSINESS: Decimal("0.00"),
            CabinClass.FIRST: Decimal("0.00"),
        },
    }

    @classmethod
    def quote_seat_fee(cls, *, order: Order, seat_layout: SeatLayout) -> dict[str, Any]:
        included = bool((order.request_snapshot or {}).get("include_seat_selection"))
        if included:
            return {
                "amount": _money_str(_MONEY_ZERO),
                "amount_decimal": _MONEY_ZERO,
                "currency": order.currency,
                "included_in_offer": True,
                "reason": "seat selection was bundled into the original offer",
            }
        matrix = cls.SEAT_PRICE_MATRIX.get(seat_layout.seat_type, cls.SEAT_PRICE_MATRIX[SeatType.STANDARD])
        amount = _money(matrix.get(order.cabin_class, _MONEY_ZERO))
        return {
            "amount": _money_str(amount),
            "amount_decimal": amount,
            "currency": order.currency,
            "included_in_offer": False,
            "reason": f"seat type={seat_layout.seat_type}, cabin={order.cabin_class}",
        }


class JourneySeatService:
    @classmethod
    def seat_map_for_member(cls, *, member, order_no: str) -> dict[str, Any]:
        order = OrderQueryService.get_for_member(member=member, order_no=order_no)
        return cls.seat_map_for_order(order=order)

    @classmethod
    def seat_map_for_order(cls, *, order: Order) -> dict[str, Any]:
        JourneyOrderGuardService.ensure_order_journey_eligible(order)
        flight_instance = order.flight_instance
        layouts = list(
            SeatLayout.objects.filter(
                aircraft_id=flight_instance.flight.aircraft_id,
                cabin_class=order.cabin_class,
            ).order_by("row_number", "seat_letter")
        )
        active_assignments = list(
            SeatAssignment.objects.select_related("order_passenger", "seat_layout")
            .filter(flight_instance=flight_instance, status=SeatAssignmentStatus.ACTIVE)
            .order_by("seat_layout__row_number", "seat_layout__seat_letter")
        )
        assigned_by_seat = {assignment.seat_layout_id: assignment for assignment in active_assignments}
        assigned_by_ticket = {
            assignment.order_ticket_id: assignment
            for assignment in active_assignments
            if assignment.order_id == order.id
        }
        seats: list[dict[str, Any]] = []
        for layout in layouts:
            assignment = assigned_by_seat.get(layout.id)
            price = JourneySeatPricingService.quote_seat_fee(order=order, seat_layout=layout)
            current_owner = None
            status = "AVAILABLE"
            if not layout.is_selectable:
                status = "BLOCKED"
            elif assignment is not None:
                if assignment.order_id == order.id:
                    status = "SELECTED_BY_ORDER"
                    current_owner = assignment.order_passenger.name
                else:
                    status = "OCCUPIED"
                    current_owner = assignment.order_passenger.name
            seats.append(
                {
                    "seat_layout_id": layout.id,
                    "seat_display": f"{layout.row_number}{layout.seat_letter}",
                    "row_number": layout.row_number,
                    "seat_letter": layout.seat_letter,
                    "seat_type": layout.seat_type,
                    "is_selectable": layout.is_selectable,
                    "status": status,
                    "current_owner": current_owner,
                    "pricing": {
                        "amount": price["amount"],
                        "currency": price["currency"],
                        "included_in_offer": price["included_in_offer"],
                    },
                }
            )

        assignments_payload = [SeatAssignmentSerializer(item).data for item in active_assignments if item.order_id == order.id]
        return {
            "order_no": order.order_no,
            "flight_instance_id": flight_instance.id,
            "cabin_class": order.cabin_class,
            "aircraft_code": flight_instance.flight.aircraft.code,
            "seat_count": len(layouts),
            "assignments": assignments_payload,
            "seats": seats,
            "passengers": [
                {
                    "order_passenger_id": passenger.id,
                    "name": passenger.name,
                    "ticket_number": next((ticket.ticket_number for ticket in order.tickets.all() if ticket.order_passenger_id == passenger.id and ticket.status == TicketStatus.ISSUED), ""),
                    "current_seat": _seat_display(assigned_by_ticket.get(next((ticket.id for ticket in order.tickets.all() if ticket.order_passenger_id == passenger.id and ticket.status == TicketStatus.ISSUED), -1))),
                }
                for passenger in order.passengers.all()
            ],
        }

    @classmethod
    def select_seat(cls, *, member, order_no: str, order_passenger_id: int, seat_layout_id: int) -> dict[str, Any]:
        with observe_business_operation("journey_seat_select"):
            with transaction.atomic():
                order = (
                    Order.objects.select_for_update()
                    .select_related("flight_instance", "flight_instance__flight", "flight_instance__flight__aircraft")
                    .prefetch_related("passengers", "tickets")
                    .get(member=member, order_no=order_no)
                )
                JourneyOrderGuardService.ensure_order_journey_eligible(order)
                ticket = JourneyOrderGuardService.active_tickets_for_order(
                    order=order,
                    passenger_ids=[order_passenger_id],
                    for_update=True,
                )[0]
                if CheckinRecord.objects.filter(order_ticket=ticket, status=CheckinStatus.CHECKED_IN).exists():
                    record_business_event(event="journey_seat_select", result="checked_in_blocked")
                    raise ValidationError("checked-in passenger cannot change seat in v1 journey flow")

                seat_layout = SeatLayout.objects.select_related("aircraft").get(id=seat_layout_id)
                cls._validate_seat_layout(order=order, seat_layout=seat_layout)

                current = JourneyOrderGuardService.active_assignment_for_ticket(ticket=ticket, for_update=True)
                if current is not None and current.seat_layout_id == seat_layout.id:
                    record_business_event(event="journey_seat_select", result="idempotent_replay")
                    return {
                        "assignment": SeatAssignmentSerializer(current).data,
                        "created": False,
                        "idempotent_replay": True,
                    }

                occupied = (
                    SeatAssignment.objects.select_for_update()
                    .filter(
                        flight_instance=order.flight_instance,
                        seat_layout=seat_layout,
                        status=SeatAssignmentStatus.ACTIVE,
                    )
                    .exclude(order_ticket=ticket)
                    .first()
                )
                if occupied is not None:
                    record_business_event(event="journey_seat_select", result="seat_occupied")
                    raise ValidationError(f"seat {seat_layout.row_number}{seat_layout.seat_letter} has already been selected")

                if current is not None:
                    current.status = SeatAssignmentStatus.RELEASED
                    current.released_at = timezone.now()
                    current.release_reason = "reassigned by passenger"
                    current.save(update_fields=["status", "released_at", "release_reason"])

                price = JourneySeatPricingService.quote_seat_fee(order=order, seat_layout=seat_layout)
                try:
                    assignment = SeatAssignment.objects.create(
                        order=order,
                        order_ticket=ticket,
                        order_passenger=ticket.order_passenger,
                        flight_instance=order.flight_instance,
                        seat_layout=seat_layout,
                        status=SeatAssignmentStatus.ACTIVE,
                        source=SeatAssignmentSource.MANUAL,
                        fee_amount=price["amount_decimal"],
                        currency=price["currency"],
                        is_auto_assigned=False,
                        note=price["reason"],
                    )
                except IntegrityError as exc:
                    record_business_event(event="journey_seat_select", result="integrity_conflict")
                    raise ValidationError("seat is no longer available; please refresh seat map") from exc

            record_business_event(event="journey_seat_select", result="success")
            return {
                "assignment": SeatAssignmentSerializer(assignment).data,
                "pricing": {
                    "amount": price["amount"],
                    "currency": price["currency"],
                    "included_in_offer": price["included_in_offer"],
                    "reason": price["reason"],
                },
                "created": True,
                "idempotent_replay": False,
            }

    @classmethod
    def release_selected_seat(cls, *, member, order_no: str, order_passenger_id: int, reason: str = "") -> dict[str, Any]:
        with observe_business_operation("journey_seat_release"):
            with transaction.atomic():
                order = Order.objects.select_for_update().get(member=member, order_no=order_no)
                JourneyOrderGuardService.ensure_order_journey_eligible(order)
                ticket = JourneyOrderGuardService.active_tickets_for_order(
                    order=order,
                    passenger_ids=[order_passenger_id],
                    for_update=True,
                )[0]
                if CheckinRecord.objects.filter(order_ticket=ticket, status=CheckinStatus.CHECKED_IN).exists():
                    record_business_event(event="journey_seat_release", result="checked_in_blocked")
                    raise ValidationError("checked-in passenger cannot release seat")
                current = JourneyOrderGuardService.active_assignment_for_ticket(ticket=ticket, for_update=True)
                if current is None:
                    record_business_event(event="journey_seat_release", result="no_assignment")
                    return {"released": False, "reason": "no active seat assignment"}
                current.status = SeatAssignmentStatus.RELEASED
                current.released_at = timezone.now()
                current.release_reason = reason or "released by passenger"
                current.save(update_fields=["status", "released_at", "release_reason"])
                record_business_event(event="journey_seat_release", result="success")
                return {
                    "released": True,
                    "assignment": SeatAssignmentSerializer(current).data,
                }

    @classmethod
    def ensure_auto_assigned(cls, *, order: Order, ticket: OrderTicket) -> SeatAssignment:
        current = JourneyOrderGuardService.active_assignment_for_ticket(ticket=ticket, for_update=True)
        if current is not None:
            return current
        layouts = list(
            SeatLayout.objects.filter(
                aircraft_id=order.flight_instance.flight.aircraft_id,
                cabin_class=order.cabin_class,
                is_selectable=True,
            ).order_by("row_number", "seat_letter")
        )
        occupied_ids = set(
            SeatAssignment.objects.select_for_update()
            .filter(flight_instance=order.flight_instance, status=SeatAssignmentStatus.ACTIVE)
            .values_list("seat_layout_id", flat=True)
        )
        chosen = next((layout for layout in layouts if layout.id not in occupied_ids), None)
        if chosen is None:
            raise ValidationError("no seat available for auto-assignment during check-in")
        price = JourneySeatPricingService.quote_seat_fee(order=order, seat_layout=chosen)
        try:
            return SeatAssignment.objects.create(
                order=order,
                order_ticket=ticket,
                order_passenger=ticket.order_passenger,
                flight_instance=order.flight_instance,
                seat_layout=chosen,
                status=SeatAssignmentStatus.ACTIVE,
                source=SeatAssignmentSource.AUTO_CHECKIN,
                fee_amount=price["amount_decimal"],
                currency=price["currency"],
                is_auto_assigned=True,
                note="auto-assigned during check-in",
            )
        except IntegrityError as exc:
            raise ValidationError("auto-assigned seat was taken concurrently; please retry") from exc

    @classmethod
    def release_assignments_for_passengers(
        cls,
        *,
        order: Order,
        order_passenger_ids: Iterable[int] | None,
        reason: str,
    ) -> dict[str, Any]:
        queryset = SeatAssignment.objects.filter(order=order, status=SeatAssignmentStatus.ACTIVE)
        if order_passenger_ids:
            queryset = queryset.filter(order_passenger_id__in=list(order_passenger_ids))
        count = 0
        for assignment in queryset.select_related("seat_layout"):
            assignment.status = SeatAssignmentStatus.RELEASED
            assignment.released_at = timezone.now()
            assignment.release_reason = reason
            assignment.save(update_fields=["status", "released_at", "release_reason"])
            count += 1
        return {"released_assignments": count}

    @staticmethod
    def _validate_seat_layout(*, order: Order, seat_layout: SeatLayout) -> None:
        if seat_layout.aircraft_id != order.flight_instance.flight.aircraft_id:
            raise ValidationError("seat does not belong to this flight aircraft")
        if seat_layout.cabin_class != order.cabin_class:
            raise ValidationError("seat cabin does not match order cabin")
        if not seat_layout.is_selectable:
            raise ValidationError("seat is not selectable")


class JourneyBaggageService:
    PRICE_PER_PIECE: dict[str, Decimal] = {
        CabinClass.ECONOMY: Decimal("140.00"),
        CabinClass.PREMIUM_ECONOMY: Decimal("110.00"),
        CabinClass.BUSINESS: Decimal("80.00"),
        CabinClass.FIRST: Decimal("60.00"),
    }
    WEIGHT_INCLUDED_PER_PIECE_KG = Decimal("23")
    OVERWEIGHT_SURCHARGE_PER_KG = Decimal("18.00")

    @classmethod
    def quote_for_member(cls, *, member, order_no: str, order_passenger_id: int, pieces: int, total_weight_kg: Decimal) -> dict[str, Any]:
        order = OrderQueryService.get_for_member(member=member, order_no=order_no)
        return cls.quote_for_order(
            order=order,
            order_passenger_id=order_passenger_id,
            pieces=pieces,
            total_weight_kg=total_weight_kg,
        )

    @classmethod
    def quote_for_order(
        cls,
        *,
        order: Order,
        order_passenger_id: int,
        pieces: int,
        total_weight_kg: Decimal,
    ) -> dict[str, Any]:
        JourneyOrderGuardService.active_tickets_for_order(order=order, passenger_ids=[order_passenger_id])
        base_price = _money(cls.PRICE_PER_PIECE.get(order.cabin_class, Decimal("140.00")) * Decimal(pieces))
        included_weight = cls.WEIGHT_INCLUDED_PER_PIECE_KG * Decimal(pieces)
        overweight = max(Decimal(str(total_weight_kg or 0)) - included_weight, Decimal("0"))
        overweight_fee = _money(overweight * cls.OVERWEIGHT_SURCHARGE_PER_KG)
        total = _money(base_price + overweight_fee)
        passenger = OrderPassenger.objects.get(id=order_passenger_id, order=order)
        existing_purchases = list(cls.active_purchases_for_passenger(order=order, order_passenger_id=order_passenger_id))
        return {
            "order_no": order.order_no,
            "order_passenger_id": order_passenger_id,
            "passenger_name": passenger.name,
            "currency": order.currency,
            "pieces": int(pieces),
            "total_weight_kg": _decimal_str(total_weight_kg),
            "included_offer_baggage_pieces": int((order.request_snapshot or {}).get("checked_baggage_pieces") or 0),
            "existing_extra_purchases": [BaggagePurchaseSerializer(item).data for item in existing_purchases],
            "breakdown": {
                "base_piece_amount": _money_str(base_price),
                "overweight_kg": _decimal_str(overweight),
                "overweight_fee_amount": _money_str(overweight_fee),
                "total_amount": _money_str(total),
            },
            "warnings": [
                "当前版本的值机/行李购买仍为 mock，不接真实支付通道。",
            ],
        }

    @classmethod
    def purchase_for_member(
        cls,
        *,
        member,
        order_no: str,
        order_passenger_id: int,
        pieces: int,
        total_weight_kg: Decimal,
        note: str = "",
    ) -> dict[str, Any]:
        with observe_business_operation("journey_baggage_purchase"):
            with transaction.atomic():
                order = Order.objects.select_for_update().get(member=member, order_no=order_no)
                quote = cls.quote_for_order(
                    order=order,
                    order_passenger_id=order_passenger_id,
                    pieces=pieces,
                    total_weight_kg=total_weight_kg,
                )
                passenger = OrderPassenger.objects.get(id=order_passenger_id, order=order)
                purchase = BaggagePurchase.objects.create(
                    order=order,
                    order_passenger=passenger,
                    pieces=int(pieces),
                    total_weight_kg=_money_decimal(total_weight_kg),
                    status=BaggagePurchaseStatus.PURCHASED,
                    amount=Decimal(quote["breakdown"]["total_amount"]),
                    currency=order.currency,
                    baggage_payload={
                        **quote,
                        "note": note or "",
                    },
                )
            record_business_event(event="journey_baggage_purchase", result="success")
            return {
                "purchase": BaggagePurchaseSerializer(purchase).data,
                "quote": quote,
            }

    @classmethod
    def active_purchases_for_passenger(cls, *, order: Order, order_passenger_id: int):
        return JourneyOrderGuardService.active_baggage_for_passenger(order=order, order_passenger_id=order_passenger_id)

    @classmethod
    def void_purchases_for_passengers(
        cls,
        *,
        order: Order,
        order_passenger_ids: Iterable[int] | None,
        reason: str,
    ) -> dict[str, Any]:
        queryset = BaggagePurchase.objects.filter(order=order, status=BaggagePurchaseStatus.PURCHASED)
        if order_passenger_ids:
            queryset = queryset.filter(order_passenger_id__in=list(order_passenger_ids))
        count = 0
        for purchase in queryset:
            purchase.status = BaggagePurchaseStatus.VOIDED
            purchase.voided_at = timezone.now()
            purchase.void_reason = reason
            purchase.save(update_fields=["status", "voided_at", "void_reason"])
            count += 1
        return {"voided_purchases": count}


class JourneyCheckinService:
    @classmethod
    def eligibility_for_member(cls, *, member, order_no: str, order_passenger_ids: list[int] | None = None) -> dict[str, Any]:
        order = OrderQueryService.get_for_member(member=member, order_no=order_no)
        return cls.eligibility_for_order(order=order, order_passenger_ids=order_passenger_ids)

    @classmethod
    def eligibility_for_order(cls, *, order: Order, order_passenger_ids: list[int] | None = None) -> dict[str, Any]:
        tickets = JourneyOrderGuardService.active_tickets_for_order(order=order, passenger_ids=order_passenger_ids)
        window = cls._checkin_window(order)
        passengers_payload: list[dict[str, Any]] = []
        for ticket in tickets:
            assignment = JourneyOrderGuardService.active_assignment_for_ticket(ticket=ticket)
            checkin = CheckinRecord.objects.select_related("seat_assignment", "seat_assignment__seat_layout").filter(order_ticket=ticket).first()
            baggage = list(JourneyBaggageService.active_purchases_for_passenger(order=order, order_passenger_id=ticket.order_passenger_id))
            reasons: list[str] = []
            eligible = True
            if window.status != "OPEN":
                eligible = False
                reasons.append(f"check-in window status={window.status}")
            if checkin is not None and checkin.status == CheckinStatus.CHECKED_IN:
                eligible = False
                reasons.append("already checked in")
            passengers_payload.append(
                {
                    "order_passenger_id": ticket.order_passenger_id,
                    "name": ticket.order_passenger.name,
                    "ticket_number": ticket.ticket_number,
                    "seat": _seat_display(assignment),
                    "checked_in": bool(checkin and checkin.status == CheckinStatus.CHECKED_IN),
                    "checked_baggage_pieces": sum(int(item.pieces) for item in baggage),
                    "eligible": eligible,
                    "reasons": reasons,
                }
            )
        return {
            "order_no": order.order_no,
            "checkin_window": window.as_dict(),
            "passengers": passengers_payload,
            "all_eligible": all(item["eligible"] for item in passengers_payload) if passengers_payload else False,
        }

    @classmethod
    def submit_for_member(
        cls,
        *,
        member,
        order_no: str,
        order_passenger_ids: list[int] | None = None,
        channel: str = "ONLINE",
    ) -> dict[str, Any]:
        with observe_business_operation("journey_checkin_submit"):
            with transaction.atomic():
                order = (
                    Order.objects.select_for_update()
                    .select_related(
                        "flight_instance",
                        "flight_instance__flight",
                        "flight_instance__flight__route",
                        "flight_instance__flight__route__origin",
                        "flight_instance__flight__route__destination",
                    )
                    .prefetch_related("passengers", "tickets")
                    .get(member=member, order_no=order_no)
                )
                tickets = JourneyOrderGuardService.active_tickets_for_order(
                    order=order,
                    passenger_ids=order_passenger_ids,
                    for_update=True,
                )
                window = cls._checkin_window(order)
                if window.status != "OPEN":
                    record_business_event(event="journey_checkin_submit", result=f"window_{window.status.lower()}")
                    raise ValidationError(f"check-in window is not open: {window.status}")

                created: list[CheckinRecord] = []
                existing: list[CheckinRecord] = []
                for ticket in tickets:
                    prior = CheckinRecord.objects.select_related("seat_assignment", "seat_assignment__seat_layout").filter(order_ticket=ticket).first()
                    if prior is not None and prior.status == CheckinStatus.CHECKED_IN:
                        existing.append(prior)
                        continue
                    seat_assignment = JourneySeatService.ensure_auto_assigned(order=order, ticket=ticket)
                    baggage = list(JourneyBaggageService.active_purchases_for_passenger(order=order, order_passenger_id=ticket.order_passenger_id))
                    total_baggage_pieces = sum(int(item.pieces) for item in baggage)
                    boarding_payload = cls._build_boarding_pass_payload(
                        order=order,
                        ticket=ticket,
                        seat_assignment=seat_assignment,
                        baggage_pieces=total_baggage_pieces,
                        channel=channel,
                    )
                    record = CheckinRecord.objects.create(
                        order=order,
                        order_ticket=ticket,
                        order_passenger=ticket.order_passenger,
                        flight_instance=order.flight_instance,
                        seat_assignment=seat_assignment,
                        status=CheckinStatus.CHECKED_IN,
                        boarding_pass_no=cls._generate_boarding_pass_no(),
                        boarding_pass_payload=boarding_payload,
                        channel=channel,
                    )
                    created.append(record)
            payload = cls.list_boarding_passes_for_order(order=order)
            payload.update(
                {
                    "created_count": len(created),
                    "existing_count": len(existing),
                    "checkin_window": window.as_dict(),
                }
            )
            record_business_event(event="journey_checkin_submit", result="success")
            return payload

    @classmethod
    def list_boarding_passes_for_member(cls, *, member, order_no: str) -> dict[str, Any]:
        order = OrderQueryService.get_for_member(member=member, order_no=order_no)
        return cls.list_boarding_passes_for_order(order=order)

    @classmethod
    def list_boarding_passes_for_order(cls, *, order: Order) -> dict[str, Any]:
        records = list(
            CheckinRecord.objects.select_related("order_passenger", "seat_assignment", "seat_assignment__seat_layout")
            .filter(order=order, status=CheckinStatus.CHECKED_IN)
            .order_by("order_passenger__sequence_no", "id")
        )
        return {
            "order_no": order.order_no,
            "boarding_passes": [CheckinRecordSerializer(item).data for item in records],
        }

    @classmethod
    def _checkin_window(cls, order: Order) -> CheckinWindow:
        departure_at = _order_departure_at(order)
        open_hours = int(getattr(settings, "JOURNEY_CHECKIN_OPEN_HOURS", 48) or 48)
        close_minutes = int(getattr(settings, "JOURNEY_CHECKIN_CLOSE_MINUTES", 45) or 45)
        opens_at = departure_at - timedelta(hours=open_hours)
        closes_at = departure_at - timedelta(minutes=close_minutes)
        now = timezone.now().astimezone(departure_at.tzinfo)
        if now < opens_at:
            status = "NOT_OPEN"
        elif now >= closes_at:
            status = "CLOSED"
        else:
            status = "OPEN"
        return CheckinWindow(opens_at=opens_at, closes_at=closes_at, departure_at=departure_at, status=status)

    @classmethod
    def _build_boarding_pass_payload(
        cls,
        *,
        order: Order,
        ticket: OrderTicket,
        seat_assignment: SeatAssignment,
        baggage_pieces: int,
        channel: str,
    ) -> dict[str, Any]:
        flight = order.flight_instance.flight
        return {
            "booking_reference": order.booking_reference,
            "order_no": order.order_no,
            "flight_display": f"{flight.airline_code}{flight.flight_no}",
            "flight_instance_id": order.flight_instance_id,
            "departure_date": order.flight_instance.departure_date.isoformat(),
            "origin": flight.route.origin.iata_code,
            "destination": flight.route.destination.iata_code,
            "scheduled_departure_time": flight.scheduled_departure_time.isoformat(),
            "scheduled_arrival_time": flight.scheduled_arrival_time.isoformat(),
            "passenger_name": ticket.order_passenger.name,
            "ticket_number": ticket.ticket_number,
            "cabin_class": order.cabin_class,
            "seat": _seat_display(seat_assignment),
            "gate": cls._mock_gate(order=order, seat_assignment=seat_assignment),
            "boarding_group": cls._boarding_group(seat_assignment=seat_assignment),
            "checked_baggage_pieces": int(baggage_pieces),
            "channel": channel,
            "barcode": secrets.token_hex(12).upper(),
            "generated_at": timezone.now().isoformat(),
        }

    @staticmethod
    def _mock_gate(*, order: Order, seat_assignment: SeatAssignment) -> str:
        return f"G{(order.flight_instance_id % 8) + 1}{seat_assignment.seat_layout.row_number % 10}"

    @staticmethod
    def _boarding_group(*, seat_assignment: SeatAssignment) -> str:
        row = seat_assignment.seat_layout.row_number
        if row <= 4:
            return "PRIORITY"
        if row <= 15:
            return "A"
        if row <= 25:
            return "B"
        return "C"

    @staticmethod
    def _generate_boarding_pass_no() -> str:
        for _ in range(20):
            candidate = f"BP{timezone.now().strftime('%y%m%d')}{''.join(secrets.choice(_BOARDING_PASS_ALPHABET) for _ in range(8))}"
            if not CheckinRecord.objects.filter(boarding_pass_no=candidate).exists():
                return candidate
        raise ValidationError("failed to generate unique boarding pass number")


class JourneyQueryService:
    @classmethod
    def overview_for_member(cls, *, member, order_no: str) -> dict[str, Any]:
        order = OrderQueryService.get_for_member(member=member, order_no=order_no)
        return cls.overview_for_order(order=order)

    @classmethod
    def overview_for_order(cls, *, order: Order) -> dict[str, Any]:
        JourneyOrderGuardService.ensure_order_journey_eligible(order)
        seat_assignments = list(
            SeatAssignment.objects.select_related("order_passenger", "seat_layout")
            .filter(order=order, status=SeatAssignmentStatus.ACTIVE)
            .order_by("order_passenger__sequence_no", "id")
        )
        baggage = list(
            BaggagePurchase.objects.select_related("order_passenger")
            .filter(order=order, status=BaggagePurchaseStatus.PURCHASED)
            .order_by("order_passenger__sequence_no", "id")
        )
        checkins = list(
            CheckinRecord.objects.select_related("order_passenger", "seat_assignment", "seat_assignment__seat_layout")
            .filter(order=order, status=CheckinStatus.CHECKED_IN)
            .order_by("order_passenger__sequence_no", "id")
        )
        eligibility = JourneyCheckinService.eligibility_for_order(order=order)
        seat_payload = [SeatAssignmentSerializer(item).data for item in seat_assignments]
        baggage_payload = [BaggagePurchaseSerializer(item).data for item in baggage]
        checkin_payload = [CheckinRecordSerializer(item).data for item in checkins]
        seat_by_passenger = {item["order_passenger"]: item for item in seat_payload}
        baggage_by_passenger = {item["order_passenger"]: item for item in baggage_payload}
        checkin_by_passenger = {item["order_passenger"]: item for item in checkin_payload}
        eligibility_by_passenger = {item["order_passenger_id"]: item for item in (eligibility.get("passengers") or [])}
        passenger_cards = []
        for passenger in order.passengers.all().order_by("sequence_no", "id"):
            passenger_cards.append(
                {
                    "order_passenger_id": passenger.id,
                    "name": passenger.name,
                    "passenger_type": passenger.passenger_type,
                    "seat": seat_by_passenger.get(passenger.id),
                    "baggage": baggage_by_passenger.get(passenger.id),
                    "checkin": checkin_by_passenger.get(passenger.id),
                    "eligibility": eligibility_by_passenger.get(passenger.id),
                }
            )

        recommended_next_action = {"key": "SEAT", "label": "去选座", "path": f"/journey/{order.order_no}/seat"}
        if any(item.get("eligible") for item in (eligibility.get("passengers") or [])):
            recommended_next_action = {"key": "CHECKIN", "label": "去值机", "path": f"/journey/{order.order_no}/checkin"}
        elif checkin_payload:
            recommended_next_action = {"key": "BOARDING_PASS", "label": "查看登机牌", "path": f"/journey/{order.order_no}/boarding-pass"}
        elif not baggage_payload:
            recommended_next_action = {"key": "BAGGAGE", "label": "购买托运", "path": f"/journey/{order.order_no}/baggage"}

        flight_snapshot = order.flight_snapshot or {}
        return {
            "order_no": order.order_no,
            "status": order.status,
            "cabin_class": order.cabin_class,
            "display": {
                "route": f"{(flight_snapshot.get('origin') or {}).get('iata_code', '-') } → {(flight_snapshot.get('destination') or {}).get('iata_code', '-')}",
                "flight_display": flight_snapshot.get("flight_display") or f"{flight_snapshot.get('airline_code', '')}{flight_snapshot.get('flight_no', '')}",
                "departure_date": flight_snapshot.get("departure_date"),
                "departure_time": flight_snapshot.get("scheduled_departure_time"),
                "arrival_time": flight_snapshot.get("scheduled_arrival_time"),
            },
            "included_offer_baggage_pieces": int((order.request_snapshot or {}).get("checked_baggage_pieces") or 0),
            "seat_assignments": seat_payload,
            "baggage_purchases": baggage_payload,
            "checkins": checkin_payload,
            "passenger_cards": passenger_cards,
            "recommended_next_action": recommended_next_action,
            "summary": {
                "active_seat_assignment_count": len(seat_assignments),
                "active_baggage_purchase_count": len(baggage),
                "checked_in_count": len(checkins),
                "eligible_active_ticket_count": sum(1 for item in eligibility["passengers"] if item["eligible"]),
                "boarding_pass_count": len(checkins),
            },
            "checkin_eligibility": eligibility,
        }


def _order_departure_at(order: Order) -> datetime:
    flight = order.flight_instance.flight
    tz_name = flight.route.origin.timezone or settings.TIME_ZONE or "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo(str(settings.TIME_ZONE or "UTC"))
    departure_date = order.flight_instance.departure_date
    departure_time: time = flight.scheduled_departure_time
    return datetime.combine(departure_date, departure_time, tzinfo=tz)


def _seat_display(assignment: SeatAssignment | None) -> str:
    if assignment is None:
        return ""
    return f"{assignment.seat_layout.row_number}{assignment.seat_layout.seat_letter}"


def _money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _money_str(value: Decimal | int | float | str) -> str:
    return f"{_money(value):.2f}"


def _money_decimal(value: Decimal | int | float | str) -> Decimal:
    return _money(value)


def _decimal_str(value: Decimal | int | float | str) -> str:
    return f"{Decimal(str(value)):.2f}"
