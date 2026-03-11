from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from apps.agent.tools import AgentToolCatalogService, AgentToolFactory
from apps.member.models import Member


@dataclass(frozen=True)
class AgentPlan:
    planner_mode: str
    intent: str
    tool_name: str
    tool_args: dict[str, Any]
    requires_confirmation: bool
    requires_auth: bool
    missing_required_fields: list[str]
    blocking_error: str
    reasoning: str
    extracted_entities: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "planner_mode": self.planner_mode,
            "intent": self.intent,
            "tool_name": self.tool_name,
            "tool_args": self.tool_args,
            "requires_confirmation": self.requires_confirmation,
            "requires_auth": self.requires_auth,
            "missing_required_fields": self.missing_required_fields,
            "blocking_error": self.blocking_error,
            "reasoning": self.reasoning,
            "extracted_entities": self.extracted_entities,
        }


_TOOL_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("pricing_preview", ("pricing preview", "定价预览", "价格预览", "preview pricing")),
    ("refund_quote", ("refund quote", "退票报价", "退款报价")),
    ("refund_submit", ("refund", "退票", "退款")),
    ("change_quote", ("change quote", "改签报价", "改签预览")),
    ("change_submit", ("change", "改签", "换到新的航班")),
    ("baggage_purchase", ("baggage purchase", "buy baggage", "购买托运", "购买行李", "买托运")),
    ("baggage_quote", ("baggage quote", "托运报价", "行李报价")),
    ("checkin_eligibility", ("checkin eligibility", "值机资格", "能不能值机", "可以值机")),
    ("checkin_submit", ("check in", "checkin", "值机", "办理值机")),
    ("boarding_passes", ("boarding pass", "boarding passes", "登机牌")),
    ("journey_overview", ("journey", "行程概览", "journey overview")),
    ("seat_map", ("seat map", "座位图")),
    ("seat_select", ("select seat", "seat select", "选座", "选一个座位")),
    ("seat_release", ("release seat", "释放座位", "取消座位")),
    ("create_hold", ("hold", "锁座", "锁库存", "占座")),
    ("create_order", ("create order", "下单", "创建订单")),
    ("create_payment_intent", ("payment intent", "支付单", "创建支付")),
    ("submit_payment_webhook", ("payment webhook", "simulate payment", "支付成功", "支付回调")),
    ("quote_offer", ("quote offer", "offer quote", "报价", "出价", "生成 offer")),
    ("search_flights", ("search flight", "search flights", "查航班", "搜索航班", "查机票", "搜索机票")),
]


class AgentPlanningService:
    @classmethod
    def plan(
        cls,
        *,
        message: str,
        explicit_tool_name: str | None,
        explicit_tool_args: dict[str, Any] | None,
        member: Member | None,
    ) -> AgentPlan:
        tool_name = (explicit_tool_name or "").strip()
        provided_args = dict(explicit_tool_args or {})
        extracted_entities = cls.extract_entities(message)

        if tool_name:
            spec = AgentToolCatalogService.spec_for(tool_name)
            merged_args = cls._finalize_args(tool_name, provided_args=provided_args, extracted_entities=extracted_entities, member=member)
            missing_required_fields = cls._missing_required_fields(tool_name, merged_args)
            blocking_error = ""
            if spec.requires_auth and member is None:
                blocking_error = f"tool {tool_name} requires login"
            return AgentPlan(
                planner_mode="EXPLICIT_TOOL",
                intent=tool_name,
                tool_name=tool_name,
                tool_args=merged_args,
                requires_confirmation=spec.requires_confirmation,
                requires_auth=spec.requires_auth,
                missing_required_fields=missing_required_fields,
                blocking_error=blocking_error,
                reasoning="explicit tool_name provided by caller",
                extracted_entities=extracted_entities,
            )

        heuristic_tool_name, reasoning = cls._heuristic_tool_name(message=message, merged_args={**extracted_entities, **provided_args})
        spec = AgentToolCatalogService.spec_for(heuristic_tool_name)
        merged_args = cls._finalize_args(heuristic_tool_name, provided_args=provided_args, extracted_entities=extracted_entities, member=member)
        missing_required_fields = cls._missing_required_fields(heuristic_tool_name, merged_args)
        blocking_error = ""
        if spec.requires_auth and member is None:
            blocking_error = f"tool {heuristic_tool_name} requires login"
        return AgentPlan(
            planner_mode="HEURISTIC",
            intent=heuristic_tool_name,
            tool_name=heuristic_tool_name,
            tool_args=merged_args,
            requires_confirmation=spec.requires_confirmation,
            requires_auth=spec.requires_auth,
            missing_required_fields=missing_required_fields,
            blocking_error=blocking_error,
            reasoning=reasoning,
            extracted_entities=extracted_entities,
        )

    @classmethod
    def extract_entities(cls, message: str) -> dict[str, Any]:
        if not message:
            return {}
        payload: dict[str, Any] = {}
        text = message.strip()
        normalized = text.lower()

        route_match = re.search(r"\b([A-Z]{3})\s*(?:->|-|到|至)\s*([A-Z]{3})\b", text)
        if route_match:
            payload["origin"] = route_match.group(1).upper()
            payload["destination"] = route_match.group(2).upper()
        else:
            route_match = re.search(r"from\s+([A-Z]{3})\s+to\s+([A-Z]{3})", normalized, flags=re.IGNORECASE)
            if route_match:
                payload["origin"] = route_match.group(1).upper()
                payload["destination"] = route_match.group(2).upper()

        if match := re.search(r"(\d{4}-\d{2}-\d{2})", text):
            payload.setdefault("departure_date", match.group(1))

        for field_name, pattern in (
            ("offer_id", r"(ofr_[A-Za-z0-9]+)"),
            ("hold_id", r"(hld_[A-Za-z0-9]+)"),
            ("new_offer_id", r"new_offer_id\s*=\s*(ofr_[A-Za-z0-9]+)"),
            ("new_hold_id", r"new_hold_id\s*=\s*(hld_[A-Za-z0-9]+)"),
            ("order_no", r"(ORD[A-Za-z0-9]+)"),
        ):
            if match := re.search(pattern, text, flags=re.IGNORECASE):
                payload[field_name] = match.group(1)

        numeric_patterns = {
            "flight_instance_id": [r"flight[_\s-]?instance[_\s-]?id\s*=\s*(\d+)", r"航班实例\s*(\d+)"],
            "order_passenger_id": [r"order[_\s-]?passenger[_\s-]?id\s*=\s*(\d+)", r"乘机人\s*(\d+)"],
            "seat_layout_id": [r"seat[_\s-]?layout[_\s-]?id\s*=\s*(\d+)", r"座位\s*layout\s*(\d+)"],
            "pieces": [r"(\d+)\s*件"],
        }
        for field_name, patterns in numeric_patterns.items():
            for pattern in patterns:
                if match := re.search(pattern, text, flags=re.IGNORECASE):
                    payload[field_name] = int(match.group(1))
                    break

        if match := re.search(r"(\d+(?:\.\d+)?)\s*kg", normalized):
            payload["total_weight_kg"] = match.group(1)

        counts = {
            "adult_count": [r"(\d+)\s*成人", r"adult[s]?\s*(\d+)"],
            "child_count": [r"(\d+)\s*儿童", r"child(?:ren)?\s*(\d+)"],
            "infant_count": [r"(\d+)\s*婴儿", r"infant[s]?\s*(\d+)"],
        }
        for field_name, patterns in counts.items():
            for pattern in patterns:
                if match := re.search(pattern, normalized, flags=re.IGNORECASE):
                    payload[field_name] = int(match.group(1))
                    break

        if match := re.search(r"cabin[_\s-]?class\s*=\s*([A-Z_]+)", text, flags=re.IGNORECASE):
            payload["cabin_class"] = match.group(1).upper()
        else:
            cabin_keywords = {
                "BUSINESS": ("商务舱", "business"),
                "PREMIUM_ECONOMY": ("高端经济舱", "premium economy"),
                "FIRST": ("头等舱", "first"),
                "ECONOMY": ("经济舱", "economy"),
            }
            for cabin, keywords in cabin_keywords.items():
                if any(keyword in normalized for keyword in keywords):
                    payload["cabin_class"] = cabin
                    break

        if "包含选座" in text or "include seat" in normalized:
            payload["include_seat_selection"] = True
        if "托运行李" in text or "checked baggage" in normalized:
            if "checked_baggage_pieces" not in payload and "pieces" in payload:
                payload["checked_baggage_pieces"] = payload["pieces"]

        return payload

    @classmethod
    def _heuristic_tool_name(cls, *, message: str, merged_args: dict[str, Any]) -> tuple[str, str]:
        text = (message or "").strip()
        normalized = text.lower()

        if not text:
            if "offer_id" in merged_args:
                return "create_hold", "inferred from offer_id in payload"
            if "hold_id" in merged_args and "passenger_ids" in merged_args:
                return "create_order", "inferred from hold_id + passenger_ids in payload"
            if "new_hold_id" in merged_args:
                return "change_submit", "inferred from new_hold_id in payload"
            if "new_offer_id" in merged_args:
                return "change_quote", "inferred from new_offer_id in payload"
            if "flight_instance_id" in merged_args:
                return "quote_offer", "inferred from flight_instance_id in payload"
            return "search_flights", "fallback to default search_flights"

        for tool_name, keywords in _TOOL_KEYWORDS:
            if any(keyword in normalized for keyword in keywords):
                return tool_name, f"matched keywords for {tool_name}"

        if all(key in merged_args for key in ("origin", "destination", "departure_date")):
            return "search_flights", "detected OD/date parameters"
        if "flight_instance_id" in merged_args:
            return "quote_offer", "detected flight_instance_id"
        if "offer_id" in merged_args:
            return "create_hold", "detected offer_id"
        if "hold_id" in merged_args:
            return "create_order", "detected hold_id"
        if "order_no" in merged_args:
            return "journey_overview", "detected order_no; defaulting to journey overview"
        return "search_flights", "fallback to search_flights"

    @classmethod
    def _finalize_args(
        cls,
        tool_name: str,
        *,
        provided_args: dict[str, Any],
        extracted_entities: dict[str, Any],
        member: Member | None,
    ) -> dict[str, Any]:
        merged = {**extracted_entities, **provided_args}
        if tool_name == "change_quote" and "new_offer_id" not in merged and "offer_id" in merged:
            merged["new_offer_id"] = merged["offer_id"]
        if tool_name == "change_submit" and "new_hold_id" not in merged and "hold_id" in merged:
            merged["new_hold_id"] = merged["hold_id"]
        if tool_name == "submit_payment_webhook" and "payment_reference" not in merged and "order_no" in merged:
            merged.setdefault("order_no", merged["order_no"])
        if tool_name == "create_order" and member is not None:
            merged.setdefault("contact_mobile", member.mobile)
        if tool_name == "baggage_quote" and "pieces" in merged and "checked_baggage_pieces" not in merged:
            merged.setdefault("pieces", merged["pieces"])
        if tool_name == "quote_offer":
            merged.setdefault("adult_count", 1)
            merged.setdefault("child_count", 0)
            merged.setdefault("infant_count", 0)
            merged.setdefault("checked_baggage_pieces", 0)
            merged.setdefault("include_seat_selection", False)
            merged.setdefault("cabin_class", "ECONOMY")
        if tool_name == "pricing_preview":
            merged.setdefault("adult_count", 1)
            merged.setdefault("child_count", 0)
            merged.setdefault("infant_count", 0)
            merged.setdefault("checked_baggage_pieces", 0)
            merged.setdefault("include_seat_selection", False)
            merged.setdefault("cabin_class", "ECONOMY")
        return merged

    @classmethod
    def _missing_required_fields(cls, tool_name: str, args: dict[str, Any]) -> list[str]:
        tool = AgentToolFactory.build_tool_map(member=None)[tool_name]
        schema_model = getattr(tool, "args_schema", None)
        if schema_model is None:
            return []
        missing: list[str] = []
        for field_name, field in schema_model.model_fields.items():
            if field.is_required() and field_name not in args:
                missing.append(field_name)
        return missing
