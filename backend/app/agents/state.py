"""Typed shared state definition for LangGraph multi-agent orchestration."""

from typing import Annotated, Any, Literal, TypedDict
import operator


def _merge_dicts(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    merged = dict(left or {})
    merged.update(right or {})
    return merged


def _append_list(left: list[Any], right: list[Any]) -> list[Any]:
    return [*(left or []), *(right or [])]


class FinVoiceState(TypedDict, total=False):
    # Identifiers & Request
    conversation_id: str
    user_id: str
    user_role: str
    user_request: str
    mode: Literal["text", "voice"]
    prompt_version: str
    uploaded_document_data: dict[str, Any] | None

    # Planning & Routing
    detected_intent: str
    extracted_entities: dict[str, Any]
    execution_plan: list[str]
    target_agents: list[str]
    task_status: str  # planning | running | awaiting_approval | completed | blocked | failed

    # Grounded Data & Results (reducers support parallel agent fan-out)
    retrieved_records: Annotated[dict[str, Any], _merge_dicts]
    financial_calculations: Annotated[dict[str, Any], _merge_dicts]
    agent_results: Annotated[dict[str, Any], _merge_dicts]
    tool_execution_logs: Annotated[list[dict[str, Any]], _append_list]
    citations: Annotated[list[dict[str, Any]], _append_list]
    timeline: Annotated[list[dict[str, Any]], _append_list]

    # Governance & Errors
    approval_request: dict[str, Any] | None
    errors: Annotated[list[str], _append_list]
    security_blocked: bool

    # Evaluation & Final Synthesis
    eval_passed: bool
    eval_feedback: str | None
    retry_count: int
    final_response: str
    total_tokens: int
    model_used: str
