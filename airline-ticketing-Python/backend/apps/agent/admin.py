from django.contrib import admin

from apps.agent.models import AgentRun, AgentSession


@admin.register(AgentSession)
class AgentSessionAdmin(admin.ModelAdmin):
    list_display = ("session_id", "member", "status", "last_intent", "last_tool_name", "updated_at")
    search_fields = ("session_id", "title", "member__mobile", "last_intent", "last_tool_name")
    list_filter = ("status", "created_at", "updated_at")
    readonly_fields = ("session_id", "created_at", "updated_at")


@admin.register(AgentRun)
class AgentRunAdmin(admin.ModelAdmin):
    list_display = ("run_id", "session", "sequence_no", "selected_tool", "status", "requires_confirmation", "created_at")
    search_fields = ("run_id", "session__session_id", "intent", "selected_tool", "user_message")
    list_filter = ("status", "requires_confirmation", "planner_mode", "created_at")
    readonly_fields = ("run_id", "created_at", "updated_at", "completed_at", "confirmed_at")
