from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from apps.agent.planner import AgentPlanningService
from apps.agent.tools import AgentToolCatalogService, AgentToolFactory


class AgentState(TypedDict, total=False):
    message: str
    explicit_tool_name: str
    explicit_tool_args: dict[str, Any]
    confirm: bool
    member: Any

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

    status: str
    error_message: str
    result_payload: dict[str, Any]
    pending_action_payload: dict[str, Any]
    summary: str
    graph_trace: list[str]


class AgentWorkflowService:
    _graph = None

    @classmethod
    def run(
        cls,
        *,
        member,
        message: str,
        explicit_tool_name: str | None = None,
        explicit_tool_args: dict[str, Any] | None = None,
        confirm: bool = False,
    ) -> dict[str, Any]:
        graph = cls._get_graph()
        state = graph.invoke(
            {
                "member": member,
                "message": message or "",
                "explicit_tool_name": explicit_tool_name or "",
                "explicit_tool_args": explicit_tool_args or {},
                "confirm": bool(confirm),
                "graph_trace": [],
            }
        )
        return {
            "planner": {
                "planner_mode": state.get("planner_mode", ""),
                "intent": state.get("intent", ""),
                "tool_name": state.get("tool_name", ""),
                "tool_args": cls._json_safe(state.get("tool_args") or {}),
                "requires_confirmation": bool(state.get("requires_confirmation", False)),
                "requires_auth": bool(state.get("requires_auth", False)),
                "missing_required_fields": state.get("missing_required_fields") or [],
                "blocking_error": state.get("blocking_error", ""),
                "reasoning": state.get("reasoning", ""),
                "extracted_entities": cls._json_safe(state.get("extracted_entities") or {}),
            },
            "status": state.get("status", "FAILED"),
            "summary": state.get("summary", ""),
            "result_payload": cls._json_safe(state.get("result_payload") or {}),
            "pending_action_payload": cls._json_safe(state.get("pending_action_payload") or {}),
            "error_message": state.get("error_message", ""),
            "graph_trace": state.get("graph_trace") or [],
        }

    @classmethod
    def _get_graph(cls):
        if cls._graph is not None:
            return cls._graph
        workflow = StateGraph(AgentState)
        workflow.add_node("plan", cls._plan_node)
        workflow.add_node("pending_confirmation", cls._pending_confirmation_node)
        workflow.add_node("execute_tool", cls._execute_tool_node)
        workflow.add_node("summarize", cls._summarize_node)
        workflow.add_edge(START, "plan")
        workflow.add_conditional_edges(
            "plan",
            cls._route_after_plan,
            {
                "pending_confirmation": "pending_confirmation",
                "execute_tool": "execute_tool",
                "summarize": "summarize",
            },
        )
        workflow.add_edge("pending_confirmation", "summarize")
        workflow.add_edge("execute_tool", "summarize")
        workflow.add_edge("summarize", END)
        cls._graph = workflow.compile()
        return cls._graph

    @classmethod
    def _plan_node(cls, state: AgentState) -> AgentState:
        plan = AgentPlanningService.plan(
            message=state.get("message", ""),
            explicit_tool_name=state.get("explicit_tool_name") or None,
            explicit_tool_args=state.get("explicit_tool_args") or {},
            member=state.get("member"),
        )
        error_message = ""
        status = state.get("status", "")
        if plan.blocking_error:
            status = "FAILED"
            error_message = plan.blocking_error
        elif plan.missing_required_fields:
            status = "FAILED"
            error_message = f"missing required fields: {', '.join(plan.missing_required_fields)}"
        return {
            "planner_mode": plan.planner_mode,
            "intent": plan.intent,
            "tool_name": plan.tool_name,
            "tool_args": plan.tool_args,
            "requires_confirmation": plan.requires_confirmation,
            "requires_auth": plan.requires_auth,
            "missing_required_fields": plan.missing_required_fields,
            "blocking_error": plan.blocking_error,
            "reasoning": plan.reasoning,
            "extracted_entities": plan.extracted_entities,
            "status": status,
            "error_message": error_message,
            "graph_trace": [*(state.get("graph_trace") or []), "plan"],
        }

    @classmethod
    def _route_after_plan(cls, state: AgentState) -> Literal["pending_confirmation", "execute_tool", "summarize"]:
        if state.get("status") == "FAILED":
            return "summarize"
        if state.get("requires_confirmation") and not state.get("confirm"):
            return "pending_confirmation"
        return "execute_tool"

    @classmethod
    def _pending_confirmation_node(cls, state: AgentState) -> AgentState:
        tool_name = state.get("tool_name") or ""
        tool_args = cls._json_safe(state.get("tool_args") or {})
        spec = AgentToolCatalogService.spec_for(tool_name)
        pending_payload = {
            "tool_name": tool_name,
            "tool_args": tool_args,
            "description": spec.description,
            "requires_confirmation": True,
            "risk_level": "transactional_write",
        }
        summary = (
            f"已识别到动作 **{tool_name}**，这是一个会修改业务状态的操作，"
            f"需要显式确认后才会执行。当前参数：{tool_args}"
        )
        return {
            "status": "PENDING_CONFIRMATION",
            "pending_action_payload": pending_payload,
            "summary": summary,
            "graph_trace": [*(state.get("graph_trace") or []), "pending_confirmation"],
        }

    @classmethod
    def _execute_tool_node(cls, state: AgentState) -> AgentState:
        tool_name = state.get("tool_name") or ""
        tool_args = state.get("tool_args") or {}
        tools = AgentToolFactory.build_tool_map(member=state.get("member"))
        try:
            result = tools[tool_name].invoke(tool_args)
            return {
                "status": "COMPLETED",
                "result_payload": cls._json_safe(result),
                "graph_trace": [*(state.get("graph_trace") or []), "execute_tool"],
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "status": "FAILED",
                "error_message": str(exc),
                "result_payload": {},
                "graph_trace": [*(state.get("graph_trace") or []), "execute_tool"],
            }

    @classmethod
    def _summarize_node(cls, state: AgentState) -> AgentState:
        trace = [*(state.get("graph_trace") or []), "summarize"]
        status = state.get("status") or "FAILED"
        if status == "FAILED":
            summary = cls._format_failure_summary(state)
        elif status == "PENDING_CONFIRMATION":
            summary = state.get("summary") or "当前操作需要确认。"
        else:
            summary = cls._format_success_summary(
                tool_name=state.get("tool_name") or "",
                result=state.get("result_payload") or {},
            )
        return {
            "summary": summary,
            "graph_trace": trace,
        }

    @classmethod
    def _format_failure_summary(cls, state: AgentState) -> str:
        blocking_error = state.get("blocking_error") or ""
        missing_required = state.get("missing_required_fields") or []
        error_message = state.get("error_message") or ""
        tool_name = state.get("tool_name") or ""
        if blocking_error:
            return f"工具 **{tool_name}** 当前无法执行：{blocking_error}。"
        if missing_required:
            return f"工具 **{tool_name}** 缺少必要参数：{', '.join(missing_required)}。"
        return f"工具 **{tool_name}** 执行失败：{error_message or 'unknown error'}。"

    @classmethod
    def _format_success_summary(cls, *, tool_name: str, result: dict[str, Any]) -> str:
        try:
            if tool_name == "search_flights":
                items = ((result.get("items") or []) if isinstance(result.get("items"), list) else [])
                total = ((result.get("meta") or {}).get("pagination") or {}).get("total", len(items))
                return f"已完成航班搜索，当前返回 {len(items)} 条结果，总数约 {total} 条。"
            if tool_name == "quote_offer":
                pricing = result.get("pricing") or {}
                return (
                    f"已生成 Offer **{result.get('offer_id', '')}**，总价 {pricing.get('grand_total', '-') } "
                    f"{result.get('currency', '')}，锁价剩余约 {result.get('remaining_seconds', 0)} 秒。"
                )
            if tool_name == "create_hold":
                inventory = result.get("inventory_after_hold") or {}
                return (
                    f"已创建 Hold **{result.get('hold_id', '')}**，锁定 {inventory.get('requested_quantity', '-') } 个座位，"
                    f"剩余可售约 {inventory.get('available', '-') }。"
                )
            if tool_name == "create_order":
                order = result.get("order") or {}
                return f"已创建订单 **{order.get('order_no', '')}**，当前状态 {order.get('status', '')}。"
            if tool_name == "create_payment_intent":
                payment = result.get("payment") or {}
                return f"已生成支付意图 **{payment.get('payment_reference', '')}**，状态 {payment.get('status', '')}。"
            if tool_name == "submit_payment_webhook":
                order = result.get("order") or {}
                return f"已模拟支付回调，订单 **{order.get('order_no', '')}** 当前状态 {order.get('status', '')}。"
            if tool_name == "refund_quote":
                breakdown = result.get("breakdown") or {}
                return f"退票报价已完成，预计可退 {breakdown.get('refundable_amount', '-') } {result.get('currency', '')}。"
            if tool_name == "refund_submit":
                service = result.get("service") or {}
                order = result.get("order") or {}
                return f"退票已提交，服务号 **{service.get('service_no', '')}**，订单状态 {order.get('status', '')}。"
            if tool_name == "change_quote":
                breakdown = result.get("breakdown") or {}
                return (
                    f"改签报价已完成，补收 {breakdown.get('additional_collection_amount', '-') }，"
                    f"剩余可退 {breakdown.get('residual_refund_amount', '-') }。"
                )
            if tool_name == "change_submit":
                service = result.get("service") or {}
                target_order = result.get("target_order") or {}
                return f"改签已提交，服务号 **{service.get('service_no', '')}**，新订单 **{target_order.get('order_no', '')}**。"
            if tool_name == "journey_overview":
                summary = result.get("summary") or {}
                return (
                    f"Journey 概览已返回：已选座 {summary.get('active_seat_assignment_count', 0)}，"
                    f"托运购买 {summary.get('active_baggage_purchase_count', 0)}，已值机 {summary.get('checked_in_count', 0)}。"
                )
            if tool_name == "seat_map":
                return f"座位图已返回，共 {result.get('seat_count', 0)} 个座位。"
            if tool_name == "seat_select":
                assignment = result.get("assignment") or result.get("seat_assignment") or {}
                seat_display = assignment.get("seat_display") or ((result.get("assignment") or {}).get("seat_display")) or ""
                return f"已完成选座，当前座位 {seat_display or '已分配'}。"
            if tool_name == "seat_release":
                return f"已释放乘机人座位，订单 {result.get('order_no', '')} 的 Journey 状态已更新。"
            if tool_name == "baggage_quote":
                breakdown = result.get("breakdown") or {}
                return f"托运报价已完成，总价 {breakdown.get('total_amount', '-') } {result.get('currency', '')}。"
            if tool_name == "baggage_purchase":
                purchase = result.get("purchase") or {}
                return f"已购买托运行李，记录 ID={purchase.get('id', '-') }，金额 {purchase.get('amount', '-') }。"
            if tool_name == "checkin_eligibility":
                return f"值机资格已检查，整体结果 all_eligible={result.get('all_eligible', False)}。"
            if tool_name == "checkin_submit":
                return f"值机已提交，新增登机牌 {result.get('created_count', 0)} 张。"
            if tool_name == "boarding_passes":
                return f"已返回登机牌列表，共 {len(result.get('boarding_passes') or [])} 张。"
            if tool_name == "pricing_preview":
                inference = result.get("inference") or {}
                return f"动态定价预览已完成，当前推理源={inference.get('source', '-') }。"
        except Exception:
            pass
        return f"工具 **{tool_name}** 已执行完成。"

    @staticmethod
    def _json_safe(value: Any) -> Any:
        if isinstance(value, dict):
            return {str(k): AgentWorkflowService._json_safe(v) for k, v in value.items()}
        if isinstance(value, list):
            return [AgentWorkflowService._json_safe(item) for item in value]
        if isinstance(value, tuple):
            return [AgentWorkflowService._json_safe(item) for item in value]
        if isinstance(value, Decimal):
            return str(value)
        if isinstance(value, (datetime, date, time)):
            return value.isoformat()
        return value
