from django.urls import path

from apps.agent import views

urlpatterns = [
    path("api/v1/agent/tools/", views.list_agent_tools, name="agent-tools"),
    path("api/v1/agent/sessions/", views.agent_sessions, name="agent-sessions"),
    path("api/v1/agent/sessions/<uuid:session_id>/", views.agent_session_detail, name="agent-session-detail"),
    path("api/v1/agent/sessions/<uuid:session_id>/runs/", views.agent_session_runs, name="agent-session-runs"),
    path(
        "api/v1/agent/sessions/<uuid:session_id>/runs/<uuid:run_id>/confirm/",
        views.confirm_agent_run,
        name="agent-run-confirm",
    ),
]
