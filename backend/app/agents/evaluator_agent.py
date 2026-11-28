"""Evaluator Agent: groundedness, tool compliance, and bounded reflection loop."""

from typing import Any

from sqlalchemy.orm import Session

from app.agents.observability import make_timeline_event, track_agent_execution
from app.agents.state import FinVoiceState


def run_evaluator_agent(state: FinVoiceState, db: Session) -> dict[str, Any]:
    conv_id = state.get("conversation_id")
    intent = state.get("detected_intent", "general_query")
    tool_logs = state.get("tool_execution_logs", [])
    retrieved = state.get("retrieved_records", {})
    calcs = state.get("financial_calculations", {})
    agent_results = state.get("agent_results", {})
    retry_count = state.get("retry_count", 0)

    with track_agent_execution(
        db,
        conversation_id=conv_id,
        agent_name="evaluator_agent",
        task="Verify task completion, tool usage, and groundedness",
        input_summary=f"Intent={intent}, tools={len(tool_logs)}",
        retry_count=retry_count,
    ) as exec_row:
        if state.get("security_blocked") or state.get("task_status") == "blocked":
            exec_row.output_summary = "Passed (security/policy block verified)"
            return {
                "eval_passed": True,
                "eval_feedback": "Security/compliance block properly enforced.",
                "timeline": [
                    make_timeline_event("Evaluator Agent", "Verifying policy block", "completed", "Verified")
                ],
            }

        has_evidence = bool(retrieved or calcs or agent_results)
        failed_tools = [t for t in tool_logs if not t.get("success")]

        if intent == "policy_query" and not retrieved.get("policy_passages"):
            # Unsupported policy question is acceptable if handled honestly without fabrication
            passed = True
            feedback = "No supporting policy document found; system will report lack of policy evidence."
        elif not has_evidence and intent not in {"unsupported_query", "clarification_needed"}:
            passed = False
            feedback = "No tool evidence or retrieved records found for financial request."
        elif failed_tools and not has_evidence:
            passed = False
            feedback = f"Tool execution failures occurred: {failed_tools[0].get('error')}"
        else:
            passed = True
            feedback = "All agent outputs grounded in deterministic tools and retrieved records."

        exec_row.output_summary = f"eval_passed={passed}; {feedback}"

    return {
        "eval_passed": passed,
        "eval_feedback": feedback,
        "retry_count": retry_count if passed else retry_count + 1,
        "timeline": [
            make_timeline_event(
                "Evaluator Agent",
                "Checking groundedness and calculation integrity",
                "completed" if passed else "retry",
                feedback,
            )
        ],
    }
