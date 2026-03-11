from __future__ import annotations

import uuid

from django.core.serializers.json import DjangoJSONEncoder
from django.db import models


class AgentSessionStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    CLOSED = "CLOSED", "Closed"


class AgentPlannerMode(models.TextChoices):
    HEURISTIC = "HEURISTIC", "Heuristic"
    EXPLICIT_TOOL = "EXPLICIT_TOOL", "Explicit Tool"


class AgentRunStatus(models.TextChoices):
    PENDING_CONFIRMATION = "PENDING_CONFIRMATION", "Pending Confirmation"
    COMPLETED = "COMPLETED", "Completed"
    FAILED = "FAILED", "Failed"
    CANCELLED = "CANCELLED", "Cancelled"


class AgentSession(models.Model):
    session_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    member = models.ForeignKey(
        "member.Member",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="agent_sessions",
    )
    title = models.CharField(max_length=128, blank=True, default="")
    status = models.CharField(max_length=16, choices=AgentSessionStatus.choices, default=AgentSessionStatus.ACTIVE)
    last_intent = models.CharField(max_length=64, blank=True, default="")
    last_tool_name = models.CharField(max_length=64, blank=True, default="")
    metadata = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_session"
        indexes = [
            models.Index(fields=["member", "status", "-updated_at"]),
        ]

    def __str__(self) -> str:
        return str(self.session_id)


class AgentRun(models.Model):
    session = models.ForeignKey(AgentSession, on_delete=models.CASCADE, related_name="runs")
    member = models.ForeignKey(
        "member.Member",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="agent_runs",
    )
    run_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    sequence_no = models.PositiveIntegerField(default=1)

    user_message = models.TextField(blank=True, default="")
    user_payload = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    planner_mode = models.CharField(
        max_length=32,
        choices=AgentPlannerMode.choices,
        default=AgentPlannerMode.HEURISTIC,
    )
    intent = models.CharField(max_length=64, blank=True, default="")
    selected_tool = models.CharField(max_length=64, blank=True, default="")
    tool_arguments = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    status = models.CharField(max_length=32, choices=AgentRunStatus.choices, default=AgentRunStatus.COMPLETED)

    requires_confirmation = models.BooleanField(default=False)
    confirmed = models.BooleanField(default=False)
    summary = models.TextField(blank=True, default="")
    graph_trace = models.JSONField(default=list, encoder=DjangoJSONEncoder)
    result_payload = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    pending_action_payload = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    error_message = models.TextField(blank=True, default="")

    confirmed_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_run"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["session", "-sequence_no"]),
            models.Index(fields=["member", "status", "-created_at"]),
            models.Index(fields=["selected_tool", "status", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["session", "sequence_no"], name="uniq_agent_run_seq_per_session"),
        ]

    def __str__(self) -> str:
        return str(self.run_id)
