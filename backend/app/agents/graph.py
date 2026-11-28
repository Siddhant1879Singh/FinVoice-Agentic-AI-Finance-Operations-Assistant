"""LangGraph StateGraph orchestrating parallel, conditional, checkpointed multi-agent workflows."""

from typing import Any
import uuid

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from sqlalchemy.orm import Session

from app.agents.communication_agent import run_communication_agent
from app.agents.compliance_agent import run_compliance_agent
from app.agents.evaluator_agent import run_evaluator_agent
from app.agents.finance_agent import run_finance_agent
from app.agents.invoice_agent import run_invoice_agent
from app.agents.research_agent import run_research_agent
from app.agents.state import FinVoiceState
from app.agents.supervisor import run_supervisor_consolidate, run_supervisor_plan

_CHECKPOINTER = MemorySaver()


def build_finvoice_graph(db: Session):
    """Build a compiled LangGraph StateGraph bound to the request's SQLAlchemy session."""

    def supervisor_plan_node(state: FinVoiceState) -> dict[str, Any]:
        return run_supervisor_plan(state, db)

    def research_node(state: FinVoiceState) -> dict[str, Any]:
        return run_research_agent(state, db)

    def finance_node(state: FinVoiceState) -> dict[str, Any]:
        return run_finance_agent(state, db)

    def dispatch_parallel_node(_state: FinVoiceState) -> dict[str, Any]:
        # Synchronization barrier after parallel research/finance fan-out
        return {}

    def compliance_node(state: FinVoiceState) -> dict[str, Any]:
        return run_compliance_agent(state, db)

    def communication_node(state: FinVoiceState) -> dict[str, Any]:
        return run_communication_agent(state, db)

    def invoice_node(state: FinVoiceState) -> dict[str, Any]:
        return run_invoice_agent(state, db)

    def evaluator_node(state: FinVoiceState) -> dict[str, Any]:
        return run_evaluator_agent(state, db)

    def consolidate_node(state: FinVoiceState) -> dict[str, Any]:
        return run_supervisor_consolidate(state, db)

    def route_after_plan(state: FinVoiceState):
        if state.get("security_blocked") or not state.get("target_agents"):
            return "consolidate"
        targets = state.get("target_agents", [])
        sends: list[Send] = []
        if "research" in targets:
            sends.append(Send("research", state))
        if "finance" in targets:
            sends.append(Send("finance", state))
        if not sends:
            return "post_gather"
        return sends

    def route_after_gather(state: FinVoiceState) -> str:
        targets = state.get("target_agents", [])
        if "invoice" in targets:
            return "invoice"
        if "compliance" in targets:
            return "compliance"
        if "communication" in targets:
            return "communication"
        return "evaluator"

    def route_after_evaluator(state: FinVoiceState) -> str:
        if state.get("eval_passed", True) or state.get("retry_count", 0) >= 2:
            return "consolidate"
        return "research"

    builder = StateGraph(FinVoiceState)
    builder.add_node("supervisor_plan", supervisor_plan_node)
    builder.add_node("research", research_node)
    builder.add_node("finance", finance_node)
    builder.add_node("post_gather", dispatch_parallel_node)
    builder.add_node("compliance", compliance_node)
    builder.add_node("communication", communication_node)
    builder.add_node("invoice", invoice_node)
    builder.add_node("evaluator", evaluator_node)
    builder.add_node("consolidate", consolidate_node)

    builder.add_edge(START, "supervisor_plan")
    builder.add_conditional_edges(
        "supervisor_plan",
        route_after_plan,
        ["research", "finance", "post_gather", "consolidate"],
    )
    builder.add_edge("research", "post_gather")
    builder.add_edge("finance", "post_gather")
    builder.add_conditional_edges(
        "post_gather",
        route_after_gather,
        {
            "invoice": "invoice",
            "compliance": "compliance",
            "communication": "communication",
            "evaluator": "evaluator",
        },
    )
    builder.add_edge("invoice", "evaluator")
    builder.add_edge("compliance", "evaluator")
    builder.add_edge("communication", "evaluator")
    builder.add_conditional_edges(
        "evaluator",
        route_after_evaluator,
        {"research": "research", "consolidate": "consolidate"},
    )
    builder.add_edge("consolidate", END)

    return builder.compile(checkpointer=_CHECKPOINTER)


def run_finvoice_workflow(
    db: Session,
    *,
    user_id: str,
    user_role: str,
    user_request: str,
    conversation_id: str | None = None,
    mode: str = "text",
    prompt_version: str = "v1.0",
    uploaded_document_data: dict[str, Any] | None = None,
) -> FinVoiceState:
    """Execute the complete multi-agent LangGraph workflow with persistent checkpointing."""
    conv_id = conversation_id or str(uuid.uuid4())
    graph = build_finvoice_graph(db)
    initial_state: FinVoiceState = {
        "conversation_id": conv_id,
        "user_id": user_id,
        "user_role": user_role,
        "user_request": user_request,
        "mode": mode,  # type: ignore[typeddict-item]
        "prompt_version": prompt_version,
        "uploaded_document_data": uploaded_document_data,
        "retrieved_records": {},
        "financial_calculations": {},
        "agent_results": {},
        "tool_execution_logs": [],
        "citations": [],
        "timeline": [],
        "errors": [],
        "retry_count": 0,
        "total_tokens": 0,
    }
    config = {"configurable": {"thread_id": f"{conv_id}:{uuid.uuid4().hex[:8]}"}}
    result = graph.invoke(initial_state, config=config)
    db.flush()
    return result
