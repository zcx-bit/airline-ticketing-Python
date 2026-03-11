from __future__ import annotations

from typing import Any

from django.db import transaction
from django.db.models import Max, Prefetch
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.agent.models import AgentPlannerMode, AgentRun, AgentRunStatus, AgentSession, AgentSessionStatus
from apps.agent.serializers import AgentRunSerializer, AgentSessionSerializer
from apps.agent.workflow import AgentWorkflowService
from apps.member.models import Member
from core.metrics import observe_business_operation, record_agent_run


class AgentSessionService:
    @classmethod
    def create_session(cls, *, member: Member | None, payload: dict[str, Any]) -> AgentSession:
        return AgentSession.objects.create(
            member=member,
            title=(payload.get("title") or "").strip(),
            metadata=payload.get("metadata") or {},
        )

    @classmethod
    def list_visible_sessions(cls, *, member: Member | None) -> list[AgentSession]:
        queryset = AgentSession.objects.order_by("-updated_at").prefetch_related(
            Prefetch("runs", queryset=AgentRun.objects.order_by("-sequence_no"))
        )
        if member is not None:
            queryset = queryset.filter(member=member)
        else:
            queryset = queryset.filter(member__isnull=True)
        return list(queryset[:20])

    @classmethod
    def get_visible_session(cls, *, member: Member | None, session_id: str) -> AgentSession:
        try:
            session = AgentSession.objects.prefetch_related(
                Prefetch("runs", queryset=AgentRun.objects.order_by("-sequence_no"))
            ).get(session_id=session_id)
        except AgentSession.DoesNotExist as exc:
            raise NotFound("agent session not found") from exc

        if session.member_id is not None and (member is None or int(session.member_id) != int(member.id)):
            raise NotFound("agent session not found")
        return session

    @classmethod
    def serialize(cls, session: AgentSession) -> dict[str, Any]:
        return AgentSessionSerializer(session).data


class AgentRunService:
    @classmethod
    def execute_run(
        cls,
        *,
        session: AgentSession,
        member: Member | None,
        payload: dict[str, Any],
    ) -> AgentRun:
        with observe_business_operation("agent_run_execute"):
            effective_member = cls._resolve_session_member(session=session, member=member)
            result = AgentWorkflowService.run(
                member=effective_member,
                message=payload.get("message") or "",
                explicit_tool_name=payload.get("tool_name") or None,
                explicit_tool_args=payload.get("tool_args") or {},
                confirm=False,
            )
            with transaction.atomic():
                session = AgentSession.objects.select_for_update().get(id=session.id)
                effective_member = cls._resolve_session_member(session=session, member=effective_member)
                next_sequence = int(session.runs.aggregate(max_seq=Max("sequence_no")).get("max_seq") or 0) + 1
                run = AgentRun.objects.create(
                    session=session,
                    member=effective_member,
                    sequence_no=next_sequence,
                    user_message=payload.get("message") or "",
                    user_payload={
                        "tool_name": payload.get("tool_name") or "",
                        "tool_args": payload.get("tool_args") or {},
                        "metadata": payload.get("metadata") or {},
                    },
                    planner_mode=result["planner"].get("planner_mode") or AgentPlannerMode.HEURISTIC,
                    intent=result["planner"].get("intent") or "",
                    selected_tool=result["planner"].get("tool_name") or "",
                    tool_arguments=result["planner"].get("tool_args") or {},
                    status=result.get("status") or AgentRunStatus.FAILED,
                    requires_confirmation=bool(result["planner"].get("requires_confirmation")),
                    confirmed=False,
                    summary=result.get("summary") or "",
                    graph_trace=result.get("graph_trace") or [],
                    result_payload=result.get("result_payload") or {},
                    pending_action_payload=result.get("pending_action_payload") or {},
                    error_message=result.get("error_message") or "",
                    completed_at=timezone.now() if result.get("status") in {AgentRunStatus.COMPLETED, AgentRunStatus.FAILED} else None,
                )
                session.last_intent = run.intent
                session.last_tool_name = run.selected_tool
                if session.status != AgentSessionStatus.ACTIVE:
                    session.status = AgentSessionStatus.ACTIVE
                session.save(update_fields=["member", "last_intent", "last_tool_name", "status", "updated_at"])
            record_agent_run(planner_mode=run.planner_mode, status=run.status)
            return run

    @classmethod
    def confirm_run(
        cls,
        *,
        session: AgentSession,
        member: Member | None,
        run_id: str,
        confirmed: bool,
    ) -> AgentRun:
        with observe_business_operation("agent_run_confirm"):
            effective_member = cls._resolve_session_member(session=session, member=member)
            try:
                run = AgentRun.objects.get(session=session, run_id=run_id)
            except AgentRun.DoesNotExist as exc:
                raise NotFound("agent run not found") from exc

            if run.status != AgentRunStatus.PENDING_CONFIRMATION:
                raise ValidationError("only pending_confirmation runs can be confirmed")

            if not confirmed:
                run.status = AgentRunStatus.CANCELLED
                run.confirmed = False
                run.summary = "已取消本次待确认动作，未对业务状态做任何修改。"
                run.pending_action_payload = {}
                run.completed_at = timezone.now()
                run.save(update_fields=["status", "confirmed", "summary", "pending_action_payload", "completed_at", "updated_at"])
                record_agent_run(planner_mode=run.planner_mode, status=run.status)
                return run

            result = AgentWorkflowService.run(
                member=effective_member,
                message=run.user_message or "",
                explicit_tool_name=run.selected_tool,
                explicit_tool_args=run.tool_arguments or {},
                confirm=True,
            )
            run.planner_mode = result["planner"].get("planner_mode") or AgentPlannerMode.EXPLICIT_TOOL
            run.intent = result["planner"].get("intent") or run.intent
            run.selected_tool = result["planner"].get("tool_name") or run.selected_tool
            run.tool_arguments = result["planner"].get("tool_args") or run.tool_arguments
            run.status = result.get("status") or AgentRunStatus.FAILED
            run.confirmed = True
            run.confirmed_at = timezone.now()
            run.summary = result.get("summary") or run.summary
            run.graph_trace = result.get("graph_trace") or run.graph_trace
            run.result_payload = result.get("result_payload") or {}
            run.pending_action_payload = result.get("pending_action_payload") or {}
            run.error_message = result.get("error_message") or ""
            run.completed_at = timezone.now()
            run.save(
                update_fields=[
                    "planner_mode",
                    "intent",
                    "selected_tool",
                    "tool_arguments",
                    "status",
                    "confirmed",
                    "confirmed_at",
                    "summary",
                    "graph_trace",
                    "result_payload",
                    "pending_action_payload",
                    "error_message",
                    "completed_at",
                    "updated_at",
                ]
            )
            session.last_intent = run.intent
            session.last_tool_name = run.selected_tool
            session.save(update_fields=["last_intent", "last_tool_name", "updated_at"])
            record_agent_run(planner_mode=run.planner_mode, status=run.status)
            return run

    @classmethod
    def serialize_run(cls, run: AgentRun) -> dict[str, Any]:
        return AgentRunSerializer(run).data

    @staticmethod
    def _resolve_session_member(*, session: AgentSession, member: Member | None) -> Member | None:
        if session.member_id is not None:
            if member is not None and int(session.member_id) != int(member.id):
                raise ValidationError("session is bound to a different member")
            return session.member
        if member is not None:
            session.member = member
            session.save(update_fields=["member", "updated_at"])
            return member
        return None
