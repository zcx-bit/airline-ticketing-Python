# Agent Service

Milestone 8 has already landed a **backend-integrated agent app** under `backend/apps/agent/`.

Current implementation:
- LangChain tools wrapping existing business services
- LangGraph workflow for `plan -> confirmation -> execute -> summarize`
- Agent session / run persistence and audit trail
- Frontend demo panel for natural-language execution and confirmation

Why this folder still exists:
- it reserves the option to split the agent runtime into a standalone service later
- current milestone keeps the integration in-process to minimize wiring and maximize reuse of the existing Django service layer

Future split candidates:
- LLM-backed planner / supervisor
- checkpoint persistence beyond the current DB run log
- external model providers / tool authorization policy / agent analytics
