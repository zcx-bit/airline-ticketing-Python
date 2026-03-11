from __future__ import annotations

from rest_framework import serializers

from apps.agent.models import AgentRun, AgentSession


class AgentToolDescriptorSerializer(serializers.Serializer):
    name = serializers.CharField()
    category = serializers.CharField()
    description = serializers.CharField()
    requires_auth = serializers.BooleanField()
    requires_confirmation = serializers.BooleanField()
    args_schema = serializers.JSONField()
    examples = serializers.ListField(child=serializers.CharField(), required=False)


class AgentSessionCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")
    metadata = serializers.JSONField(required=False)


class AgentRunRequestSerializer(serializers.Serializer):
    message = serializers.CharField(required=False, allow_blank=True, default="")
    tool_name = serializers.CharField(required=False, allow_blank=False)
    tool_args = serializers.JSONField(required=False)
    metadata = serializers.JSONField(required=False)

    def validate(self, attrs):
        message = (attrs.get("message") or "").strip()
        tool_name = (attrs.get("tool_name") or "").strip()
        if not message and not tool_name:
            raise serializers.ValidationError("either message or tool_name must be provided")
        attrs["message"] = message
        if tool_name:
            attrs["tool_name"] = tool_name
        return attrs


class AgentRunConfirmSerializer(serializers.Serializer):
    confirmed = serializers.BooleanField(required=False, default=True)


class AgentRunSerializer(serializers.ModelSerializer):
    session_id = serializers.UUIDField(source="session.session_id", read_only=True)
    member_mobile = serializers.CharField(source="member.mobile", read_only=True)

    class Meta:
        model = AgentRun
        fields = [
            "id",
            "run_id",
            "session_id",
            "member",
            "member_mobile",
            "sequence_no",
            "user_message",
            "user_payload",
            "planner_mode",
            "intent",
            "selected_tool",
            "tool_arguments",
            "status",
            "requires_confirmation",
            "confirmed",
            "summary",
            "graph_trace",
            "result_payload",
            "pending_action_payload",
            "error_message",
            "confirmed_at",
            "completed_at",
            "created_at",
            "updated_at",
        ]


class AgentSessionSerializer(serializers.ModelSerializer):
    runs = AgentRunSerializer(many=True, read_only=True)
    run_count = serializers.SerializerMethodField()
    member_mobile = serializers.CharField(source="member.mobile", read_only=True)

    class Meta:
        model = AgentSession
        fields = [
            "id",
            "session_id",
            "member",
            "member_mobile",
            "title",
            "status",
            "last_intent",
            "last_tool_name",
            "metadata",
            "run_count",
            "runs",
            "created_at",
            "updated_at",
        ]

    def get_run_count(self, obj: AgentSession) -> int:
        prefetched = getattr(obj, "runs", None)
        if prefetched is not None and hasattr(prefetched, "all"):
            try:
                return prefetched.count()
            except Exception:
                pass
        return obj.runs.count()
