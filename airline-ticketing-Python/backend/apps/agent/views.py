from __future__ import annotations

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.request import Request

from apps.agent.serializers import (
    AgentRunConfirmSerializer,
    AgentRunRequestSerializer,
    AgentSessionCreateSerializer,
)
from apps.agent.services import AgentRunService, AgentSessionService
from apps.agent.tools import AgentToolCatalogService
from core.api import ok


@api_view(["GET"])
@permission_classes([AllowAny])
def list_agent_tools(request: Request):
    return ok(AgentToolCatalogService.list_descriptors())


@api_view(["GET", "POST"])
@permission_classes([AllowAny])
def agent_sessions(request: Request):
    member = _current_member(request)
    if request.method == "GET":
        sessions = AgentSessionService.list_visible_sessions(member=member)
        return ok([AgentSessionService.serialize(session) for session in sessions])

    serializer = AgentSessionCreateSerializer(data=request.data or {})
    serializer.is_valid(raise_exception=True)
    session = AgentSessionService.create_session(member=member, payload=serializer.validated_data)
    return ok(AgentSessionService.serialize(session))


@api_view(["GET"])
@permission_classes([AllowAny])
def agent_session_detail(request: Request, session_id: str):
    member = _current_member(request)
    session = AgentSessionService.get_visible_session(member=member, session_id=session_id)
    return ok(AgentSessionService.serialize(session))


@api_view(["POST"])
@permission_classes([AllowAny])
def agent_session_runs(request: Request, session_id: str):
    member = _current_member(request)
    session = AgentSessionService.get_visible_session(member=member, session_id=session_id)
    serializer = AgentRunRequestSerializer(data=request.data or {})
    serializer.is_valid(raise_exception=True)
    run = AgentRunService.execute_run(session=session, member=member, payload=serializer.validated_data)
    return ok(AgentRunService.serialize_run(run))


@api_view(["POST"])
@permission_classes([AllowAny])
def confirm_agent_run(request: Request, session_id: str, run_id: str):
    member = _current_member(request)
    session = AgentSessionService.get_visible_session(member=member, session_id=session_id)
    serializer = AgentRunConfirmSerializer(data=request.data or {})
    serializer.is_valid(raise_exception=True)
    run = AgentRunService.confirm_run(
        session=session,
        member=member,
        run_id=run_id,
        confirmed=serializer.validated_data.get("confirmed", True),
    )
    return ok(AgentRunService.serialize_run(run))


def _current_member(request: Request):
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        return user
    return None
