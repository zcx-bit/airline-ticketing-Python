from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, time
from decimal import Decimal
from typing import Any

from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field
from rest_framework.exceptions import ValidationError

from apps.inventory.services import InventoryHoldService
from apps.journey.services import JourneyBaggageService, JourneyCheckinService, JourneyQueryService, JourneySeatService
from apps.member.models import Member
from apps.offers.serializers import OfferQuoteRequestSerializer
from apps.offers.services import OfferQuoteService
from apps.orders.models import Order
from apps.orders.serializers import CreateOrderRequestSerializer, PaymentIntentRequestSerializer, PaymentWebhookRequestSerializer
from apps.orders.services import OrderCreationService, PaymentIntentService, PaymentWebhookService
from apps.pricing.serializers import PricingPreviewRequestSerializer
from apps.pricing.services import PricingInferenceService
from apps.servicing.serializers import (
    ChangeQuoteRequestSerializer,
    ChangeSubmitRequestSerializer,
    RefundQuoteRequestSerializer,
    RefundSubmitRequestSerializer,
)
from apps.servicing.services import ChangeService, RefundService
from apps.shopping.serializers import FlightSearchQuerySerializer
from apps.shopping.services import FlightSearchParams, FlightSearchService
from apps.supply.models import CabinClass


@dataclass(frozen=True)
class AgentToolSpec:
    name: str
    category: str
    description: str
    requires_auth: bool = False
    requires_confirmation: bool = False
    examples: list[str] = field(default_factory=list)


class SearchFlightsInput(BaseModel):
    origin: str = Field(..., description="IATA 出发机场三字码，例如 PEK")
    destination: str = Field(..., description="IATA 到达机场三字码，例如 SHA")
    departure_date: date = Field(..., description="出发日期，格式 YYYY-MM-DD")
    airline_code: str | None = Field(default=None, description="可选航司代码")
    departure_time_from: time | None = Field(default=None, description="可选起飞时间下界 HH:MM[:SS]")
    departure_time_to: time | None = Field(default=None, description="可选起飞时间上界 HH:MM[:SS]")
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    sort: str = Field(default=FlightSearchQuerySerializer.SORT_DEPARTURE_TIME)


class QuoteOfferInput(BaseModel):
    flight_instance_id: int = Field(..., gt=0)
    cabin_class: str = Field(default=CabinClass.ECONOMY)
    adult_count: int = Field(default=1, ge=1, le=9)
    child_count: int = Field(default=0, ge=0, le=8)
    infant_count: int = Field(default=0, ge=0, le=4)
    checked_baggage_pieces: int = Field(default=0, ge=0, le=9)
    include_seat_selection: bool = Field(default=False)


class CreateHoldInput(BaseModel):
    offer_id: str = Field(..., description="由 quote_offer 返回的 offer_id")


class CreateOrderInput(BaseModel):
    hold_id: str = Field(...)
    passenger_ids: list[int] = Field(..., min_length=1)
    contact_name: str = Field(..., min_length=1, max_length=64)
    contact_mobile: str = Field(..., min_length=1, max_length=32)
    idempotency_key: str | None = Field(default=None, max_length=64)


class CreatePaymentIntentInput(BaseModel):
    order_no: str = Field(...)
    provider: str = Field(default="MOCK_PAY")


class SubmitPaymentWebhookInput(BaseModel):
    order_no: str | None = Field(default=None)
    payment_reference: str | None = Field(default=None)
    provider: str = Field(default="MOCK_PAY")
    provider_transaction_id: str | None = Field(default=None)
    provider_event_id: str | None = Field(default=None)
    status: str = Field(default="SUCCEEDED")
    paid_amount: Decimal | None = Field(default=None)
    currency: str = Field(default="CNY")


class RefundQuoteInput(BaseModel):
    order_no: str = Field(...)
    passenger_ids: list[int] | None = Field(default=None)


class RefundSubmitInput(BaseModel):
    order_no: str = Field(...)
    passenger_ids: list[int] | None = Field(default=None)
    idempotency_key: str | None = Field(default=None, max_length=64)


class ChangeQuoteInput(BaseModel):
    order_no: str = Field(...)
    new_offer_id: str = Field(...)


class ChangeSubmitInput(BaseModel):
    order_no: str = Field(...)
    new_hold_id: str = Field(...)
    idempotency_key: str | None = Field(default=None, max_length=64)


class JourneyOverviewInput(BaseModel):
    order_no: str = Field(...)


class SeatMapInput(BaseModel):
    order_no: str = Field(...)


class SeatSelectInput(BaseModel):
    order_no: str = Field(...)
    order_passenger_id: int = Field(..., gt=0)
    seat_layout_id: int = Field(..., gt=0)


class SeatReleaseInput(BaseModel):
    order_no: str = Field(...)
    order_passenger_id: int = Field(..., gt=0)
    reason: str = Field(default="", max_length=255)


class BaggageQuoteInput(BaseModel):
    order_no: str = Field(...)
    order_passenger_id: int = Field(..., gt=0)
    pieces: int = Field(..., ge=1, le=8)
    total_weight_kg: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))


class BaggagePurchaseInput(BaggageQuoteInput):
    note: str = Field(default="", max_length=255)


class CheckinEligibilityInput(BaseModel):
    order_no: str = Field(...)
    order_passenger_ids: list[int] | None = Field(default=None)


class CheckinSubmitInput(CheckinEligibilityInput):
    channel: str = Field(default="ONLINE")


class BoardingPassesInput(BaseModel):
    order_no: str = Field(...)


class PricingPreviewInput(BaseModel):
    flight_instance_id: int = Field(..., gt=0)
    cabin_class: str = Field(default=CabinClass.ECONOMY)
    adult_count: int = Field(default=1, ge=1)
    child_count: int = Field(default=0, ge=0)
    infant_count: int = Field(default=0, ge=0)
    checked_baggage_pieces: int = Field(default=0, ge=0)
    include_seat_selection: bool = Field(default=False)


TOOL_SPECS: dict[str, AgentToolSpec] = {
    "search_flights": AgentToolSpec(
        name="search_flights",
        category="shopping",
        description="查询指定出发地、目的地和日期的航班列表。",
        examples=["查一下 2026-03-10 PEK 到 SHA 的航班", "search flights PEK SHA 2026-03-10"],
    ),
    "quote_offer": AgentToolSpec(
        name="quote_offer",
        category="offer",
        description="基于 flight_instance_id 和旅客结构生成动态报价 Offer。",
        examples=["给 flight_instance_id=1 出一张经济舱 2 成人的报价"],
    ),
    "create_hold": AgentToolSpec(
        name="create_hold",
        category="inventory",
        description="基于 Offer 创建库存 Hold（锁座/锁舱位）。",
        requires_auth=True,
        requires_confirmation=True,
        examples=["锁住 offer_id=ofr_xxx 这张报价"],
    ),
    "create_order": AgentToolSpec(
        name="create_order",
        category="order",
        description="基于 Hold 创建订单快照。",
        requires_auth=True,
        requires_confirmation=True,
        examples=["用 hold_id=hld_xxx 给乘机人 [1,2] 下单"],
    ),
    "create_payment_intent": AgentToolSpec(
        name="create_payment_intent",
        category="payment",
        description="为订单创建 mock 支付意图。",
        requires_auth=True,
        examples=["给订单 ORDxxx 创建支付单"],
    ),
    "submit_payment_webhook": AgentToolSpec(
        name="submit_payment_webhook",
        category="payment",
        description="模拟第三方支付 webhook 回调，推动出票。",
        requires_confirmation=True,
        examples=["模拟订单 ORDxxx 支付成功"],
    ),
    "refund_quote": AgentToolSpec(
        name="refund_quote",
        category="servicing",
        description="对订单做退票报价。",
        requires_auth=True,
        examples=["给订单 ORDxxx 做退票报价"],
    ),
    "refund_submit": AgentToolSpec(
        name="refund_submit",
        category="servicing",
        description="提交退票请求，回收已确认库存。",
        requires_auth=True,
        requires_confirmation=True,
        examples=["把订单 ORDxxx 退掉"],
    ),
    "change_quote": AgentToolSpec(
        name="change_quote",
        category="servicing",
        description="对订单做改签报价。",
        requires_auth=True,
        examples=["订单 ORDxxx 改签到 offer_id=ofr_xxx，先报价"],
    ),
    "change_submit": AgentToolSpec(
        name="change_submit",
        category="servicing",
        description="提交改签，生成衍生订单。",
        requires_auth=True,
        requires_confirmation=True,
        examples=["提交订单 ORDxxx 的改签，new_hold_id=hld_xxx"],
    ),
    "journey_overview": AgentToolSpec(
        name="journey_overview",
        category="journey",
        description="查看订单的 Journey 概览（座位、托运、值机资格）。",
        requires_auth=True,
        examples=["查看订单 ORDxxx 的行程概览"],
    ),
    "seat_map": AgentToolSpec(
        name="seat_map",
        category="journey",
        description="查询订单对应航班的座位图。",
        requires_auth=True,
        examples=["查看订单 ORDxxx 的座位图"],
    ),
    "seat_select": AgentToolSpec(
        name="seat_select",
        category="journey",
        description="为订单内某位乘机人选择座位。",
        requires_auth=True,
        requires_confirmation=True,
        examples=["给订单 ORDxxx 的乘机人 5 选 seat_layout_id=33"],
    ),
    "seat_release": AgentToolSpec(
        name="seat_release",
        category="journey",
        description="释放订单内某位乘机人的已选座位。",
        requires_auth=True,
        requires_confirmation=True,
        examples=["释放订单 ORDxxx 乘机人 5 的座位"],
    ),
    "baggage_quote": AgentToolSpec(
        name="baggage_quote",
        category="journey",
        description="为订单内某位乘机人做额外托运报价。",
        requires_auth=True,
        examples=["给订单 ORDxxx 乘机人 5 报价 2 件 35kg 托运"],
    ),
    "baggage_purchase": AgentToolSpec(
        name="baggage_purchase",
        category="journey",
        description="为订单内某位乘机人购买额外托运行李。",
        requires_auth=True,
        requires_confirmation=True,
        examples=["给订单 ORDxxx 乘机人 5 购买 2 件 35kg 托运"],
    ),
    "checkin_eligibility": AgentToolSpec(
        name="checkin_eligibility",
        category="journey",
        description="检查订单内旅客是否满足值机条件。",
        requires_auth=True,
        examples=["检查订单 ORDxxx 能不能值机"],
    ),
    "checkin_submit": AgentToolSpec(
        name="checkin_submit",
        category="journey",
        description="提交值机，生成登机牌。",
        requires_auth=True,
        requires_confirmation=True,
        examples=["给订单 ORDxxx 办理值机"],
    ),
    "boarding_passes": AgentToolSpec(
        name="boarding_passes",
        category="journey",
        description="查看订单的登机牌列表。",
        requires_auth=True,
        examples=["查看订单 ORDxxx 的登机牌"],
    ),
    "pricing_preview": AgentToolSpec(
        name="pricing_preview",
        category="pricing",
        description="预览当前动态定价模型在某个航班上下文中的推理结果。",
        examples=["预览 flight_instance_id=1 的动态定价上下文"],
    ),
}


def _ensure_member(member: Member | None, *, tool_name: str) -> Member:
    if member is None or not getattr(member, "is_authenticated", False):
        raise ValidationError(f"tool {tool_name} requires an authenticated member")
    return member


class AgentToolFactory:
    @classmethod
    def build_tool_map(cls, *, member: Member | None = None) -> dict[str, BaseTool]:
        return {
            "search_flights": cls._search_flights_tool(member),
            "quote_offer": cls._quote_offer_tool(member),
            "create_hold": cls._create_hold_tool(member),
            "create_order": cls._create_order_tool(member),
            "create_payment_intent": cls._create_payment_intent_tool(member),
            "submit_payment_webhook": cls._submit_payment_webhook_tool(member),
            "refund_quote": cls._refund_quote_tool(member),
            "refund_submit": cls._refund_submit_tool(member),
            "change_quote": cls._change_quote_tool(member),
            "change_submit": cls._change_submit_tool(member),
            "journey_overview": cls._journey_overview_tool(member),
            "seat_map": cls._seat_map_tool(member),
            "seat_select": cls._seat_select_tool(member),
            "seat_release": cls._seat_release_tool(member),
            "baggage_quote": cls._baggage_quote_tool(member),
            "baggage_purchase": cls._baggage_purchase_tool(member),
            "checkin_eligibility": cls._checkin_eligibility_tool(member),
            "checkin_submit": cls._checkin_submit_tool(member),
            "boarding_passes": cls._boarding_passes_tool(member),
            "pricing_preview": cls._pricing_preview_tool(member),
        }

    @staticmethod
    def _search_flights_tool(member: Member | None) -> BaseTool:
        @tool("search_flights", args_schema=SearchFlightsInput)
        def search_flights(
            origin: str,
            destination: str,
            departure_date: date,
            airline_code: str | None = None,
            departure_time_from: time | None = None,
            departure_time_to: time | None = None,
            page: int = 1,
            page_size: int = 20,
            sort: str = FlightSearchQuerySerializer.SORT_DEPARTURE_TIME,
        ) -> dict[str, Any]:
            """Search available flight instances for one-way shopping."""
            payload = {
                "origin": origin,
                "destination": destination,
                "departure_date": departure_date.isoformat(),
                "page": page,
                "page_size": page_size,
                "sort": sort,
            }
            if airline_code is not None:
                payload["airline_code"] = airline_code
            if departure_time_from is not None:
                payload["departure_time_from"] = departure_time_from.isoformat()
            if departure_time_to is not None:
                payload["departure_time_to"] = departure_time_to.isoformat()
            serializer = FlightSearchQuerySerializer(data=payload)
            serializer.is_valid(raise_exception=True)
            params = FlightSearchParams.from_validated_data(serializer.validated_data)
            return FlightSearchService.search(params)

        return search_flights

    @staticmethod
    def _quote_offer_tool(member: Member | None) -> BaseTool:
        @tool("quote_offer", args_schema=QuoteOfferInput)
        def quote_offer(
            flight_instance_id: int,
            cabin_class: str = CabinClass.ECONOMY,
            adult_count: int = 1,
            child_count: int = 0,
            infant_count: int = 0,
            checked_baggage_pieces: int = 0,
            include_seat_selection: bool = False,
        ) -> dict[str, Any]:
            """Generate a dynamic priced offer for a concrete flight instance."""
            serializer = OfferQuoteRequestSerializer(
                data={
                    "flight_instance_id": flight_instance_id,
                    "cabin_class": cabin_class,
                    "adult_count": adult_count,
                    "child_count": child_count,
                    "infant_count": infant_count,
                    "checked_baggage_pieces": checked_baggage_pieces,
                    "include_seat_selection": include_seat_selection,
                }
            )
            serializer.is_valid(raise_exception=True)
            return OfferQuoteService.quote(serializer.validated_data)

        return quote_offer

    @staticmethod
    def _create_hold_tool(member: Member | None) -> BaseTool:
        @tool("create_hold", args_schema=CreateHoldInput)
        def create_hold(offer_id: str) -> dict[str, Any]:
            """Create a cabin-inventory hold from an ACTIVE offer."""
            auth_member = _ensure_member(member, tool_name="create_hold")
            offer_payload = OfferQuoteService.get_offer(offer_id)
            return InventoryHoldService.create_from_offer_payload(offer_payload, member=auth_member)

        return create_hold

    @staticmethod
    def _create_order_tool(member: Member | None) -> BaseTool:
        @tool("create_order", args_schema=CreateOrderInput)
        def create_order(
            hold_id: str,
            passenger_ids: list[int],
            contact_name: str,
            contact_mobile: str,
            idempotency_key: str | None = None,
        ) -> dict[str, Any]:
            """Create an order snapshot from a valid hold."""
            auth_member = _ensure_member(member, tool_name="create_order")
            serializer = CreateOrderRequestSerializer(
                data={
                    "hold_id": hold_id,
                    "passenger_ids": passenger_ids,
                    "contact_name": contact_name,
                    "contact_mobile": contact_mobile,
                    "idempotency_key": idempotency_key,
                }
            )
            serializer.is_valid(raise_exception=True)
            return OrderCreationService.create_order(member=auth_member, payload=serializer.validated_data)

        return create_order

    @staticmethod
    def _create_payment_intent_tool(member: Member | None) -> BaseTool:
        @tool("create_payment_intent", args_schema=CreatePaymentIntentInput)
        def create_payment_intent(order_no: str, provider: str = "MOCK_PAY") -> dict[str, Any]:
            """Create a mock payment intent for an order."""
            auth_member = _ensure_member(member, tool_name="create_payment_intent")
            serializer = PaymentIntentRequestSerializer(data={"order_no": order_no, "provider": provider})
            serializer.is_valid(raise_exception=True)
            return PaymentIntentService.create_intent(
                member=auth_member,
                order_no=serializer.validated_data["order_no"],
                provider=serializer.validated_data.get("provider", "MOCK_PAY"),
            )

        return create_payment_intent

    @staticmethod
    def _submit_payment_webhook_tool(member: Member | None) -> BaseTool:
        @tool("submit_payment_webhook", args_schema=SubmitPaymentWebhookInput)
        def submit_payment_webhook(
            order_no: str | None = None,
            payment_reference: str | None = None,
            provider: str = "MOCK_PAY",
            provider_transaction_id: str | None = None,
            provider_event_id: str | None = None,
            status: str = "SUCCEEDED",
            paid_amount: Decimal | None = None,
            currency: str = "CNY",
        ) -> dict[str, Any]:
            """Simulate a payment provider webhook for demo payment completion."""
            resolved_reference = payment_reference
            resolved_amount = paid_amount
            if resolved_reference is None:
                if not order_no:
                    raise ValidationError("either order_no or payment_reference must be provided")
                order = Order.objects.select_related("payment").get(order_no=order_no)
                payment = getattr(order, "payment", None)
                if payment is None:
                    raise ValidationError("order has no payment intent yet")
                resolved_reference = payment.payment_reference
                if resolved_amount is None:
                    resolved_amount = payment.expected_amount
                currency = payment.currency or currency
            serializer = PaymentWebhookRequestSerializer(
                data={
                    "payment_reference": resolved_reference,
                    "provider": provider,
                    "provider_transaction_id": provider_transaction_id or "",
                    "provider_event_id": provider_event_id or "",
                    "status": status,
                    "paid_amount": resolved_amount,
                    "currency": currency,
                    "raw_payload": {},
                }
            )
            serializer.is_valid(raise_exception=True)
            return PaymentWebhookService.handle_webhook(serializer.validated_data)

        return submit_payment_webhook

    @staticmethod
    def _refund_quote_tool(member: Member | None) -> BaseTool:
        @tool("refund_quote", args_schema=RefundQuoteInput)
        def refund_quote(order_no: str, passenger_ids: list[int] | None = None) -> dict[str, Any]:
            """Preview refund fee and refundable amount for an order."""
            auth_member = _ensure_member(member, tool_name="refund_quote")
            payload = {}
            if passenger_ids is not None:
                payload["passenger_ids"] = passenger_ids
            serializer = RefundQuoteRequestSerializer(data=payload)
            serializer.is_valid(raise_exception=True)
            order = (
                Order.objects.select_related("flight_instance", "flight_instance__flight")
                .prefetch_related("tickets", "passengers")
                .get(member=auth_member, order_no=order_no)
            )
            return RefundService.quote(order=order, passenger_ids=serializer.validated_data.get("passenger_ids"))

        return refund_quote

    @staticmethod
    def _refund_submit_tool(member: Member | None) -> BaseTool:
        @tool("refund_submit", args_schema=RefundSubmitInput)
        def refund_submit(order_no: str, passenger_ids: list[int] | None = None, idempotency_key: str | None = None) -> dict[str, Any]:
            """Submit a refund operation for an order."""
            auth_member = _ensure_member(member, tool_name="refund_submit")
            payload = {}
            if passenger_ids is not None:
                payload["passenger_ids"] = passenger_ids
            if idempotency_key is not None:
                payload["idempotency_key"] = idempotency_key
            serializer = RefundSubmitRequestSerializer(data=payload)
            serializer.is_valid(raise_exception=True)
            return RefundService.submit(
                member=auth_member,
                order_no=order_no,
                passenger_ids=serializer.validated_data.get("passenger_ids"),
                idempotency_key=serializer.validated_data.get("idempotency_key"),
            )

        return refund_submit

    @staticmethod
    def _change_quote_tool(member: Member | None) -> BaseTool:
        @tool("change_quote", args_schema=ChangeQuoteInput)
        def change_quote(order_no: str, new_offer_id: str) -> dict[str, Any]:
            """Preview change/reissue settlement for an order and target offer."""
            auth_member = _ensure_member(member, tool_name="change_quote")
            serializer = ChangeQuoteRequestSerializer(data={"new_offer_id": new_offer_id})
            serializer.is_valid(raise_exception=True)
            order = (
                Order.objects.select_related("flight_instance", "flight_instance__flight")
                .prefetch_related("tickets", "passengers")
                .get(member=auth_member, order_no=order_no)
            )
            return ChangeService.quote(order=order, new_offer_id=serializer.validated_data["new_offer_id"])

        return change_quote

    @staticmethod
    def _change_submit_tool(member: Member | None) -> BaseTool:
        @tool("change_submit", args_schema=ChangeSubmitInput)
        def change_submit(order_no: str, new_hold_id: str, idempotency_key: str | None = None) -> dict[str, Any]:
            """Submit an order change using a new confirmed hold target."""
            auth_member = _ensure_member(member, tool_name="change_submit")
            serializer = ChangeSubmitRequestSerializer(
                data={
                    "new_hold_id": new_hold_id,
                    "idempotency_key": idempotency_key,
                }
            )
            serializer.is_valid(raise_exception=True)
            return ChangeService.submit(
                member=auth_member,
                order_no=order_no,
                new_hold_id=serializer.validated_data["new_hold_id"],
                idempotency_key=serializer.validated_data.get("idempotency_key"),
            )

        return change_submit

    @staticmethod
    def _journey_overview_tool(member: Member | None) -> BaseTool:
        @tool("journey_overview", args_schema=JourneyOverviewInput)
        def journey_overview(order_no: str) -> dict[str, Any]:
            """Read seat / baggage / check-in overview for an order."""
            auth_member = _ensure_member(member, tool_name="journey_overview")
            return JourneyQueryService.overview_for_member(member=auth_member, order_no=order_no)

        return journey_overview

    @staticmethod
    def _seat_map_tool(member: Member | None) -> BaseTool:
        @tool("seat_map", args_schema=SeatMapInput)
        def seat_map(order_no: str) -> dict[str, Any]:
            """Read seat map for a ticketed order."""
            auth_member = _ensure_member(member, tool_name="seat_map")
            return JourneySeatService.seat_map_for_member(member=auth_member, order_no=order_no)

        return seat_map

    @staticmethod
    def _seat_select_tool(member: Member | None) -> BaseTool:
        @tool("seat_select", args_schema=SeatSelectInput)
        def seat_select(order_no: str, order_passenger_id: int, seat_layout_id: int) -> dict[str, Any]:
            """Select a seat for a specific order passenger."""
            auth_member = _ensure_member(member, tool_name="seat_select")
            return JourneySeatService.select_seat(
                member=auth_member,
                order_no=order_no,
                order_passenger_id=order_passenger_id,
                seat_layout_id=seat_layout_id,
            )

        return seat_select

    @staticmethod
    def _seat_release_tool(member: Member | None) -> BaseTool:
        @tool("seat_release", args_schema=SeatReleaseInput)
        def seat_release(order_no: str, order_passenger_id: int, reason: str = "") -> dict[str, Any]:
            """Release a previously selected seat for a passenger."""
            auth_member = _ensure_member(member, tool_name="seat_release")
            return JourneySeatService.release_selected_seat(
                member=auth_member,
                order_no=order_no,
                order_passenger_id=order_passenger_id,
                reason=reason,
            )

        return seat_release

    @staticmethod
    def _baggage_quote_tool(member: Member | None) -> BaseTool:
        @tool("baggage_quote", args_schema=BaggageQuoteInput)
        def baggage_quote(order_no: str, order_passenger_id: int, pieces: int, total_weight_kg: Decimal = Decimal("0.00")) -> dict[str, Any]:
            """Preview baggage purchase pricing for a passenger."""
            auth_member = _ensure_member(member, tool_name="baggage_quote")
            return JourneyBaggageService.quote_for_member(
                member=auth_member,
                order_no=order_no,
                order_passenger_id=order_passenger_id,
                pieces=pieces,
                total_weight_kg=total_weight_kg,
            )

        return baggage_quote

    @staticmethod
    def _baggage_purchase_tool(member: Member | None) -> BaseTool:
        @tool("baggage_purchase", args_schema=BaggagePurchaseInput)
        def baggage_purchase(
            order_no: str,
            order_passenger_id: int,
            pieces: int,
            total_weight_kg: Decimal = Decimal("0.00"),
            note: str = "",
        ) -> dict[str, Any]:
            """Purchase extra baggage for a passenger."""
            auth_member = _ensure_member(member, tool_name="baggage_purchase")
            return JourneyBaggageService.purchase_for_member(
                member=auth_member,
                order_no=order_no,
                order_passenger_id=order_passenger_id,
                pieces=pieces,
                total_weight_kg=total_weight_kg,
                note=note,
            )

        return baggage_purchase

    @staticmethod
    def _checkin_eligibility_tool(member: Member | None) -> BaseTool:
        @tool("checkin_eligibility", args_schema=CheckinEligibilityInput)
        def checkin_eligibility(order_no: str, order_passenger_ids: list[int] | None = None) -> dict[str, Any]:
            """Check whether passengers are eligible for check-in."""
            auth_member = _ensure_member(member, tool_name="checkin_eligibility")
            return JourneyCheckinService.eligibility_for_member(
                member=auth_member,
                order_no=order_no,
                order_passenger_ids=order_passenger_ids,
            )

        return checkin_eligibility

    @staticmethod
    def _checkin_submit_tool(member: Member | None) -> BaseTool:
        @tool("checkin_submit", args_schema=CheckinSubmitInput)
        def checkin_submit(order_no: str, order_passenger_ids: list[int] | None = None, channel: str = "ONLINE") -> dict[str, Any]:
            """Submit online check-in and generate boarding passes."""
            auth_member = _ensure_member(member, tool_name="checkin_submit")
            return JourneyCheckinService.submit_for_member(
                member=auth_member,
                order_no=order_no,
                order_passenger_ids=order_passenger_ids,
                channel=channel,
            )

        return checkin_submit

    @staticmethod
    def _boarding_passes_tool(member: Member | None) -> BaseTool:
        @tool("boarding_passes", args_schema=BoardingPassesInput)
        def boarding_passes(order_no: str) -> dict[str, Any]:
            """List boarding passes for an order."""
            auth_member = _ensure_member(member, tool_name="boarding_passes")
            return JourneyCheckinService.list_boarding_passes_for_member(member=auth_member, order_no=order_no)

        return boarding_passes

    @staticmethod
    def _pricing_preview_tool(member: Member | None) -> BaseTool:
        @tool("pricing_preview", args_schema=PricingPreviewInput)
        def pricing_preview(
            flight_instance_id: int,
            cabin_class: str = CabinClass.ECONOMY,
            adult_count: int = 1,
            child_count: int = 0,
            infant_count: int = 0,
            checked_baggage_pieces: int = 0,
            include_seat_selection: bool = False,
        ) -> dict[str, Any]:
            """Preview the ML/rule pricing inference context without creating an offer."""
            serializer = PricingPreviewRequestSerializer(
                data={
                    "flight_instance_id": flight_instance_id,
                    "cabin_class": cabin_class,
                    "adult_count": adult_count,
                    "child_count": child_count,
                    "infant_count": infant_count,
                    "checked_baggage_pieces": checked_baggage_pieces,
                    "include_seat_selection": include_seat_selection,
                }
            )
            serializer.is_valid(raise_exception=True)
            return PricingInferenceService.preview_offer_context(params=serializer.validated_data)

        return pricing_preview


class AgentToolCatalogService:
    @classmethod
    def list_descriptors(cls) -> list[dict[str, Any]]:
        sample_tools = AgentToolFactory.build_tool_map(member=None)
        payload: list[dict[str, Any]] = []
        for name, spec in TOOL_SPECS.items():
            tool_obj = sample_tools[name]
            schema = {}
            args_schema = getattr(tool_obj, "args_schema", None)
            if args_schema is not None:
                try:
                    schema = args_schema.model_json_schema()
                except Exception:
                    schema = {}
            payload.append(
                {
                    "name": spec.name,
                    "category": spec.category,
                    "description": spec.description,
                    "requires_auth": spec.requires_auth,
                    "requires_confirmation": spec.requires_confirmation,
                    "args_schema": schema,
                    "examples": spec.examples,
                }
            )
        return sorted(payload, key=lambda item: (item["category"], item["name"]))

    @classmethod
    def spec_for(cls, tool_name: str) -> AgentToolSpec:
        try:
            return TOOL_SPECS[tool_name]
        except KeyError as exc:
            raise ValidationError(f"unsupported tool_name: {tool_name}") from exc
