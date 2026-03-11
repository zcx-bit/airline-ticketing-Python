from __future__ import annotations

import secrets
import string
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from kombu.exceptions import OperationalError
from rest_framework.exceptions import NotFound, ValidationError

from apps.inventory.services import InventoryHoldService
from apps.member.models import Member, Passenger
from apps.orders.models import (
    Order,
    OrderPassenger,
    OrderStatus,
    OrderTicket,
    PaymentRecord,
    PaymentStatus,
    TicketStatus,
)
from apps.orders.serializers import OrderDetailSerializer, PaymentRecordSerializer
from core.metrics import observe_business_operation, record_business_event


_ORDER_NO_PREFIX = "ORD"
_PAYMENT_REF_PREFIX = "PAY"
_BOOKING_REFERENCE_ALPHABET = string.ascii_uppercase + string.digits
_TICKET_NUMBER_PREFIX = "781"


class OrderQueryService:
    @staticmethod
    def base_queryset():
        return (
            Order.objects.select_related(
                "member",
                "source_order",
                "flight_instance",
                "flight_instance__flight",
                "flight_instance__flight__route",
                "flight_instance__flight__route__origin",
                "flight_instance__flight__route__destination",
                "flight_instance__flight__aircraft",
            )
            .prefetch_related("passengers", "tickets", "payment")
            .order_by("-created_at")
        )

    @classmethod
    def get_for_member(cls, *, member: Member, order_no: str) -> Order:
        try:
            return cls.base_queryset().get(member=member, order_no=order_no)
        except Order.DoesNotExist as exc:
            raise NotFound("order not found") from exc

    @classmethod
    def serialize(cls, order: Order) -> dict[str, Any]:
        return OrderDetailSerializer(order).data

    @classmethod
    def build_available_actions(cls, order: Order) -> dict[str, Any]:
        now = timezone.now()
        active_ticket_count = order.tickets.filter(status=TicketStatus.ISSUED).count()
        hold_valid = bool(order.hold_expires_at is None or order.hold_expires_at > now)
        can_continue_payment = order.status in {OrderStatus.PENDING_PAYMENT, OrderStatus.PAYMENT_FAILED} and hold_valid
        can_enter_journey = order.status in {OrderStatus.TICKETED, OrderStatus.PARTIALLY_REFUNDED} and active_ticket_count > 0

        can_checkin = False
        journey_summary: dict[str, Any] | None = None
        try:
            if can_enter_journey:
                from apps.journey.services import JourneyQueryService

                journey_payload = JourneyQueryService.overview_for_order(order=order)
                journey_summary = {
                    "summary": journey_payload.get("summary") or {},
                    "checkin_eligibility": journey_payload.get("checkin_eligibility") or {},
                }
                can_checkin = any(item.get("eligible") for item in (journey_payload.get("checkin_eligibility") or {}).get("passengers", []))
        except Exception:
            journey_summary = None
            can_checkin = False

        return {
            "can_continue_payment": can_continue_payment,
            "can_refund": can_enter_journey and active_ticket_count > 0,
            "can_change": can_enter_journey and active_ticket_count > 0,
            "can_enter_journey": can_enter_journey,
            "can_checkin": can_checkin,
            "can_view_boarding_pass": can_enter_journey,
            "hold_valid": hold_valid,
            "journey": journey_summary,
        }

    @classmethod
    def serialize_summary(cls, order: Order) -> dict[str, Any]:
        from apps.servicing.serializers import ServiceRecordSerializer

        detail = cls.serialize(order)
        flight_snapshot = detail.get("flight_snapshot") or detail.get("flight") or {}
        services = ServiceRecordSerializer(order.service_records.order_by("-created_at")[:5], many=True).data
        available_actions = cls.build_available_actions(order)

        journey_payload: dict[str, Any] | None = None
        seat_by_passenger: dict[int, dict[str, Any]] = {}
        baggage_by_passenger: dict[int, dict[str, Any]] = {}
        checkin_by_passenger: dict[int, dict[str, Any]] = {}
        try:
            from apps.journey.services import JourneyQueryService

            if available_actions.get("can_enter_journey"):
                journey_payload = JourneyQueryService.overview_for_order(order=order)
                seat_by_passenger = {item.get("order_passenger"): item for item in (journey_payload.get("seat_assignments") or [])}
                baggage_by_passenger = {item.get("order_passenger"): item for item in (journey_payload.get("baggage_purchases") or [])}
                checkin_by_passenger = {item.get("order_passenger"): item for item in (journey_payload.get("checkins") or [])}
        except Exception:
            journey_payload = None
            seat_by_passenger = {}
            baggage_by_passenger = {}
            checkin_by_passenger = {}

        tickets_by_passenger = {item.get("order_passenger"): item for item in detail.get("tickets") or []}
        passenger_cards = []
        for passenger in detail.get("passengers") or []:
            passenger_id = passenger.get("id")
            ticket = tickets_by_passenger.get(passenger_id)
            seat = seat_by_passenger.get(passenger_id)
            baggage = baggage_by_passenger.get(passenger_id)
            checkin = checkin_by_passenger.get(passenger_id)
            passenger_cards.append(
                {
                    "order_passenger_id": passenger_id,
                    "name": passenger.get("name"),
                    "passenger_type": passenger.get("passenger_type"),
                    "passenger_type_display": passenger.get("passenger_type_display"),
                    "ticket_number": (ticket or {}).get("ticket_number"),
                    "ticket_status": (ticket or {}).get("status"),
                    "ticket_status_display": (ticket or {}).get("status_display"),
                    "seat": (seat or {}).get("seat_display"),
                    "seat_status": (seat or {}).get("status"),
                    "baggage": {
                        "pieces": (baggage or {}).get("pieces"),
                        "weight_kg": (baggage or {}).get("total_weight_kg"),
                        "status": (baggage or {}).get("status"),
                    },
                    "checkin": {
                        "status": (checkin or {}).get("status"),
                        "boarding_pass_no": (checkin or {}).get("boarding_pass_no"),
                        "checked_in_at": (checkin or {}).get("checked_in_at"),
                    },
                }
            )

        recommended_next_action = None
        if available_actions.get("can_continue_payment"):
            recommended_next_action = {"key": "PAY", "label": "继续支付", "path": f"/booking/pay/{order.order_no}"}
        elif available_actions.get("can_checkin"):
            recommended_next_action = {"key": "CHECKIN", "label": "立即值机", "path": f"/journey/{order.order_no}/checkin"}
        elif available_actions.get("can_enter_journey"):
            recommended_next_action = {"key": "JOURNEY", "label": "进入出行服务", "path": f"/journey/{order.order_no}"}
        elif available_actions.get("can_view_boarding_pass"):
            recommended_next_action = {"key": "BOARDING_PASS", "label": "查看登机牌", "path": f"/journey/{order.order_no}/boarding-pass"}

        timeline = [
            {"key": "created", "label": "订单创建", "at": detail.get("created_at"), "completed": bool(detail.get("created_at"))},
            {"key": "paid", "label": "支付完成", "at": detail.get("payment_succeeded_at"), "completed": bool(detail.get("payment_succeeded_at"))},
            {"key": "inventory", "label": "库存确认", "at": detail.get("inventory_confirmed_at"), "completed": bool(detail.get("inventory_confirmed_at"))},
            {"key": "ticketing", "label": "出票开始", "at": detail.get("ticketing_started_at"), "completed": bool(detail.get("ticketing_started_at"))},
            {"key": "ticketed", "label": "出票完成", "at": detail.get("ticketed_at"), "completed": bool(detail.get("ticketed_at"))},
        ]

        return {
            "order": detail,
            "display": {
                "route": f"{(flight_snapshot.get('origin') or {}).get('iata_code', '-') } → {(flight_snapshot.get('destination') or {}).get('iata_code', '-')}",
                "flight_display": flight_snapshot.get("flight_display") or f"{flight_snapshot.get('airline_code', '')}{flight_snapshot.get('flight_no', '')}",
                "departure_date": flight_snapshot.get("departure_date"),
                "departure_time": flight_snapshot.get("scheduled_departure_time"),
                "arrival_time": flight_snapshot.get("scheduled_arrival_time"),
                "cabin_class": detail.get("cabin_class"),
            },
            "available_actions": available_actions,
            "service_records": services,
            "passenger_cards": passenger_cards,
            "journey_snapshot": journey_payload,
            "recommended_next_action": recommended_next_action,
            "timeline": timeline,
        }


class OrderCreationService:
    @classmethod
    def create_order(cls, *, member: Member, payload: dict[str, Any]) -> dict[str, Any]:
        with observe_business_operation("order_create"):
            hold_id = payload["hold_id"]
            idempotency_key = payload.get("idempotency_key")

            if idempotency_key:
                existing = OrderQueryService.base_queryset().filter(member=member, idempotency_key=idempotency_key).first()
                if existing is not None:
                    record_business_event(event="order_create", result="idempotent_replay")
                    return {
                        "order": OrderQueryService.serialize(existing),
                        "created": False,
                        "idempotent_replay": True,
                    }

            existing_by_hold = OrderQueryService.base_queryset().filter(member=member, hold_id=hold_id).first()
            if existing_by_hold is not None:
                record_business_event(event="order_create", result="hold_replay")
                return {
                    "order": OrderQueryService.serialize(existing_by_hold),
                    "created": False,
                    "idempotent_replay": True,
                }

            hold_payload = InventoryHoldService.get_hold(hold_id)
            cls._validate_hold_ownership(hold_payload=hold_payload, member=member)

            passenger_ids = payload["passenger_ids"]
            passengers = list(Passenger.objects.filter(member=member, id__in=passenger_ids).order_by("id"))
            if len(passengers) != len(passenger_ids):
                record_business_event(event="order_create", result="invalid_passenger_ids")
                raise ValidationError("some passenger_ids do not belong to the current member")
            if len({p.id for p in passengers}) != len(passenger_ids):
                record_business_event(event="order_create", result="duplicate_passenger_ids")
                raise ValidationError("passenger_ids contains duplicates")

            request_snapshot = dict(hold_payload.get("request") or {})
            seated_travelers = int(request_snapshot.get("seated_travelers") or 0)
            if len(passengers) != seated_travelers:
                record_business_event(event="order_create", result="passenger_count_mismatch")
                raise ValidationError(
                    f"selected passenger count ({len(passengers)}) does not match held seated travelers ({seated_travelers})"
                )

            with transaction.atomic():
                if idempotency_key:
                    existing = OrderQueryService.base_queryset().filter(member=member, idempotency_key=idempotency_key).first()
                    if existing is not None:
                        record_business_event(event="order_create", result="idempotent_replay")
                        return {
                            "order": OrderQueryService.serialize(existing),
                            "created": False,
                            "idempotent_replay": True,
                        }

                existing_by_hold = OrderQueryService.base_queryset().filter(member=member, hold_id=hold_id).first()
                if existing_by_hold is not None:
                    record_business_event(event="order_create", result="hold_replay")
                    return {
                        "order": OrderQueryService.serialize(existing_by_hold),
                        "created": False,
                        "idempotent_replay": True,
                    }

                order = Order.objects.create(
                    member=member,
                    order_no=cls._generate_order_no(),
                    hold_id=hold_id,
                    offer_id=hold_payload["offer_id"],
                    flight_instance_id=int(hold_payload["flight"]["flight_instance_id"]),
                    cabin_class=request_snapshot["cabin_class"],
                    status=OrderStatus.PENDING_PAYMENT,
                    currency=hold_payload["currency"],
                    total_amount=Decimal(str(hold_payload["pricing_snapshot"]["grand_total"])),
                    pricing_snapshot=hold_payload["pricing_snapshot"],
                    fare_rules_snapshot=hold_payload.get("fare_rules_snapshot") or {},
                    request_snapshot=request_snapshot,
                    flight_snapshot=hold_payload["flight"],
                    contact_name=payload["contact_name"],
                    contact_mobile=payload["contact_mobile"],
                    hold_expires_at=_parse_iso_datetime(hold_payload.get("expires_at")),
                    idempotency_key=idempotency_key,
                )

                OrderPassenger.objects.bulk_create(
                    [
                        OrderPassenger(
                            order=order,
                            member_passenger=passenger,
                            sequence_no=index,
                            name=passenger.name,
                            id_card=passenger.id_card,
                            passenger_type=passenger.passenger_type,
                        )
                        for index, passenger in enumerate(passengers, start=1)
                    ]
                )

            order = OrderQueryService.get_for_member(member=member, order_no=order.order_no)
            record_business_event(event="order_create", result="success")
            return {
                "order": OrderQueryService.serialize(order),
                "created": True,
                "idempotent_replay": False,
            }

    @staticmethod
    def _validate_hold_ownership(*, hold_payload: dict[str, Any], member: Member) -> None:
        hold_member_id = (hold_payload.get("member") or {}).get("id")
        if hold_member_id and int(hold_member_id) != int(member.id):
            raise ValidationError("hold does not belong to the current member")

    @staticmethod
    def _generate_order_no() -> str:
        return f"{_ORDER_NO_PREFIX}{timezone.now().strftime('%Y%m%d%H%M%S')}{secrets.token_hex(3).upper()}"


class PaymentIntentService:
    @classmethod
    def create_intent(cls, *, member: Member, order_no: str, provider: str) -> dict[str, Any]:
        with observe_business_operation("payment_intent_create"):
            provider = (provider or getattr(settings, "ORDER_DEFAULT_PAYMENT_PROVIDER", "MOCK_PAY") or "MOCK_PAY").upper()
            with transaction.atomic():
                order = Order.objects.select_for_update().get(member=member, order_no=order_no)
                if order.status in {OrderStatus.CANCELLED, OrderStatus.TICKETED, OrderStatus.REFUNDED, OrderStatus.EXCHANGED}:
                    record_business_event(event="payment_intent_create", result="invalid_order_status")
                    raise ValidationError(f"order status {order.status} cannot create a new payment intent")
                if order.hold_expires_at and order.hold_expires_at <= timezone.now():
                    record_business_event(event="payment_intent_create", result="expired_hold")
                    raise ValidationError("hold has expired; payment intent is no longer accepted")

                defaults = {
                    "payment_reference": cls._generate_payment_reference(),
                    "provider": provider,
                    "status": PaymentStatus.INITIATED,
                    "expected_amount": order.total_amount,
                    "currency": order.currency,
                    "last_payload": {},
                }
                payment, created = PaymentRecord.objects.get_or_create(order=order, defaults=defaults)
                if not created:
                    payment.provider = provider
                    payment.expected_amount = order.total_amount
                    payment.currency = order.currency
                    if payment.status == PaymentStatus.FAILED:
                        payment.status = PaymentStatus.INITIATED
                        payment.failure_reason = ""
                    payment.save(update_fields=["provider", "expected_amount", "currency", "status", "failure_reason", "updated_at"])

            expires_at = min(
                timezone.now() + timedelta(seconds=int(getattr(settings, "ORDER_PAYMENT_INTENT_TTL_SECONDS", 900))),
                order.hold_expires_at or (timezone.now() + timedelta(seconds=int(getattr(settings, "ORDER_PAYMENT_INTENT_TTL_SECONDS", 900)))),
            )
            payment = PaymentRecord.objects.get(order=order)
            payment_data = PaymentRecordSerializer(payment).data
            record_business_event(event="payment_intent_create", result="success")
            return {
                "order_no": order.order_no,
                "order_status": order.status,
                "provider": payment.provider,
                "payment": payment_data,
                "expires_at": expires_at.isoformat(),
                "remaining_seconds": max(0, int((expires_at - timezone.now()).total_seconds())),
                "mock_payment_payload": {
                    "payment_reference": payment.payment_reference,
                    "provider": payment.provider,
                    "status": "SUCCEEDED",
                    "paid_amount": str(order.total_amount),
                    "currency": order.currency,
                    "provider_transaction_id": f"txn_{uuid4().hex[:18]}",
                    "provider_event_id": f"evt_{uuid4().hex[:18]}",
                },
            }

    @staticmethod
    def _generate_payment_reference() -> str:
        return f"{_PAYMENT_REF_PREFIX}{timezone.now().strftime('%Y%m%d%H%M%S')}{secrets.token_hex(3).upper()}"


class PaymentWebhookService:
    @classmethod
    def handle_webhook(cls, payload: dict[str, Any]) -> dict[str, Any]:
        with observe_business_operation("payment_webhook"):
            payment_reference = payload["payment_reference"]
            with transaction.atomic():
                try:
                    payment = PaymentRecord.objects.select_for_update().select_related("order", "order__member").get(
                        payment_reference=payment_reference
                    )
                except PaymentRecord.DoesNotExist as exc:
                    record_business_event(event="payment_webhook", result="payment_not_found")
                    raise NotFound("payment_reference not found") from exc

                order = Order.objects.select_for_update().get(id=payment.order_id)
                provider_transaction_id = payload.get("provider_transaction_id", "")
                provider_event_id = payload.get("provider_event_id", "")
                provider = (payload.get("provider") or payment.provider or "MOCK_PAY").upper()
                event_status = payload["status"]
                paid_amount = Decimal(str(payload["paid_amount"]))
                currency = payload.get("currency") or payment.currency or order.currency

                if payment.status == PaymentStatus.SUCCEEDED:
                    payment.last_payload = payload.get("raw_payload") or payload
                    payment.save(update_fields=["last_payload", "updated_at"])
                    order = OrderQueryService.base_queryset().get(id=order.id)
                    record_business_event(event="payment_webhook", result="idempotent_replay")
                    return {
                        "order": OrderQueryService.serialize(order),
                        "payment": PaymentRecordSerializer(payment).data,
                        "event_applied": False,
                        "idempotent_replay": True,
                    }

                if currency != order.currency:
                    record_business_event(event="payment_webhook", result="currency_mismatch")
                    raise ValidationError("payment currency does not match order currency")
                if paid_amount != order.total_amount:
                    record_business_event(event="payment_webhook", result="amount_mismatch")
                    raise ValidationError("payment amount does not match order total")

                payment.provider = provider
                payment.provider_transaction_id = provider_transaction_id
                payment.provider_event_id = provider_event_id
                payment.last_payload = payload.get("raw_payload") or payload
                payment.paid_amount = paid_amount

                if event_status == "FAILED":
                    payment.status = PaymentStatus.FAILED
                    payment.failure_reason = "provider webhook marked payment as FAILED"
                    payment.save(
                        update_fields=[
                            "provider",
                            "provider_transaction_id",
                            "provider_event_id",
                            "last_payload",
                            "paid_amount",
                            "status",
                            "failure_reason",
                            "updated_at",
                        ]
                    )
                    order.status = OrderStatus.PAYMENT_FAILED
                    order.last_error = payment.failure_reason
                    order.save(update_fields=["status", "last_error", "updated_at"])
                    order = OrderQueryService.base_queryset().get(id=order.id)
                    record_business_event(event="payment_webhook", result="failed")
                    return {
                        "order": OrderQueryService.serialize(order),
                        "payment": PaymentRecordSerializer(payment).data,
                        "event_applied": True,
                        "idempotent_replay": False,
                    }

                payment.status = PaymentStatus.SUCCEEDED
                payment.failure_reason = ""
                payment.succeeded_at = timezone.now()
                payment.save(
                    update_fields=[
                        "provider",
                        "provider_transaction_id",
                        "provider_event_id",
                        "last_payload",
                        "paid_amount",
                        "status",
                        "failure_reason",
                        "succeeded_at",
                        "updated_at",
                    ]
                )

                order.status = OrderStatus.PAID
                order.payment_succeeded_at = timezone.now()
                order.last_error = ""
                order.save(update_fields=["status", "payment_succeeded_at", "last_error", "updated_at"])
                transaction.on_commit(lambda: TicketingDispatchService.dispatch(order.id))

            order = OrderQueryService.base_queryset().get(id=order.id)
            payment = PaymentRecord.objects.get(id=payment.id)
            record_business_event(event="payment_webhook", result="success")
            return {
                "order": OrderQueryService.serialize(order),
                "payment": PaymentRecordSerializer(payment).data,
                "event_applied": True,
                "idempotent_replay": False,
            }



class TicketingDispatchService:
    @classmethod
    def dispatch(cls, order_id: int) -> dict[str, str]:
        with observe_business_operation("ticketing_dispatch"):
            from apps.orders.tasks import issue_order_tickets_task

            eager = bool(getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False))
            inline_fallback = bool(getattr(settings, "ORDER_TICKETING_INLINE_FALLBACK", True))
            try:
                result = issue_order_tickets_task.apply(args=[order_id]) if eager else issue_order_tickets_task.delay(order_id)
                mode = "celery_eager" if eager else "celery_async"
            except OperationalError:
                if not inline_fallback:
                    record_business_event(event="ticketing_dispatch", result="broker_error")
                    raise
                result = issue_order_tickets_task.apply(args=[order_id])
                mode = "inline_fallback"
            except Exception:
                if not inline_fallback:
                    record_business_event(event="ticketing_dispatch", result="dispatch_error")
                    raise
                result = issue_order_tickets_task.apply(args=[order_id])
                mode = "inline_fallback"

            task_id = getattr(result, "id", "") or ""
            Order.objects.filter(id=order_id).update(ticketing_task_id=task_id)
            record_business_event(event="ticketing_dispatch", result=mode)
            return {"task_id": task_id, "mode": mode}



class TicketingService:
    @classmethod
    def issue_order_tickets(cls, order_id: int) -> dict[str, Any]:
        with observe_business_operation("ticket_issue"):
            try:
                with transaction.atomic():
                    order = (
                        Order.objects.select_for_update()
                        .select_related("payment", "flight_instance", "member")
                        .prefetch_related("passengers", "tickets")
                        .get(id=order_id)
                    )
                    if order.status == OrderStatus.TICKETED and order.tickets.exists():
                        record_business_event(event="ticket_issue", result="already_ticketed")
                        return OrderQueryService.serialize(OrderQueryService.base_queryset().get(id=order.id))
                    if order.status not in {OrderStatus.PAID, OrderStatus.TICKETING, OrderStatus.TICKETING_FAILED}:
                        record_business_event(event="ticket_issue", result="skipped_invalid_status")
                        return OrderQueryService.serialize(OrderQueryService.base_queryset().get(id=order.id))

                    now = timezone.now()
                    order.status = OrderStatus.TICKETING
                    if order.ticketing_started_at is None:
                        order.ticketing_started_at = now
                    order.last_error = ""
                    order.save(update_fields=["status", "ticketing_started_at", "last_error", "updated_at"])

                    if order.inventory_confirmed_at is None:
                        InventoryHoldService.confirm_hold(order.hold_id)
                        order.inventory_confirmed_at = now
                        order.save(update_fields=["inventory_confirmed_at", "updated_at"])

                    if not order.booking_reference:
                        order.booking_reference = cls._generate_booking_reference()
                        order.save(update_fields=["booking_reference", "updated_at"])

                    existing_passenger_ids = set(order.tickets.values_list("order_passenger_id", flat=True))
                    new_tickets: list[OrderTicket] = []
                    for passenger in order.passengers.all():
                        if passenger.id in existing_passenger_ids:
                            continue
                        new_tickets.append(
                            OrderTicket(
                                order=order,
                                order_passenger=passenger,
                                ticket_number=cls._generate_ticket_number(),
                                status=TicketStatus.ISSUED,
                                ticket_payload={
                                    "booking_reference": order.booking_reference,
                                    "flight_instance_id": order.flight_instance_id,
                                    "cabin_class": order.cabin_class,
                                    "passenger_name": passenger.name,
                                    "issued_at": now.isoformat(),
                                },
                            )
                        )
                    if new_tickets:
                        OrderTicket.objects.bulk_create(new_tickets)

                    order.status = OrderStatus.TICKETED
                    order.ticketed_at = timezone.now()
                    order.last_error = ""
                    order.save(update_fields=["status", "ticketed_at", "last_error", "updated_at"])
            except Exception as exc:
                with transaction.atomic():
                    try:
                        failed_order = Order.objects.select_for_update().get(id=order_id)
                        failed_order.status = OrderStatus.TICKETING_FAILED
                        failed_order.last_error = str(exc)
                        failed_order.save(update_fields=["status", "last_error", "updated_at"])
                    except Order.DoesNotExist:
                        pass
                record_business_event(event="ticket_issue", result="failed")
                raise

            order = OrderQueryService.base_queryset().get(id=order_id)
            record_business_event(event="ticket_issue", result="success")
            return OrderQueryService.serialize(order)

    @staticmethod
    def _generate_booking_reference() -> str:
        for _ in range(20):
            candidate = "".join(secrets.choice(_BOOKING_REFERENCE_ALPHABET) for _ in range(6))
            if not Order.objects.filter(booking_reference=candidate).exists():
                return candidate
        raise ValidationError("failed to generate unique booking reference")

    @staticmethod
    def _generate_ticket_number() -> str:
        for _ in range(20):
            candidate = f"{_TICKET_NUMBER_PREFIX}{timezone.now().strftime('%y%m%d')}{secrets.randbelow(10**6):06d}"
            if not OrderTicket.objects.filter(ticket_number=candidate).exists():
                return candidate
        raise ValidationError("failed to generate unique ticket number")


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
