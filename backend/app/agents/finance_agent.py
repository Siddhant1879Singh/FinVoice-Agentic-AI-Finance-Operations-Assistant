"""Finance Analysis Agent: strictly deterministic Decimal calculations and explanations."""

from typing import Any

from sqlalchemy.orm import Session

from app.agents.observability import make_timeline_event, track_agent_execution
from app.agents.state import FinVoiceState
from app.tools import tool_registry


def run_finance_agent(state: FinVoiceState, db: Session) -> dict[str, Any]:
    intent = state.get("detected_intent", "general_query")
    entities = state.get("extracted_entities", {})
    req = state.get("user_request", "")
    conv_id = state.get("conversation_id")
    ctx = {
        "user_id": state.get("user_id"),
        "user_role": state.get("user_role", "finance_analyst"),
        "conversation_id": conv_id,
    }

    calculations: dict[str, Any] = {}
    tool_logs: list[dict[str, Any]] = []

    with track_agent_execution(
        db,
        conversation_id=conv_id,
        agent_name="finance_agent",
        task=f"Run deterministic financial calculations for '{intent}'",
        input_summary=req,
        retry_count=state.get("retry_count", 0),
    ) as exec_row:
        vendor_name = entities.get("vendor_name")
        currency = entities.get("currency")
        min_days = int(entities.get("min_days_overdue", 30 if "30" in req else 1))

        if intent in {"overdue_invoices", "vendor_reminder"} or "overdue" in req.lower():
            res = tool_registry.execute(
                db,
                "finance_agent",
                "get_overdue_invoices",
                {
                    "min_days_overdue": min_days,
                    "vendor_name": vendor_name,
                    "currency": currency,
                },
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(res.model_dump())
            if res.success and res.data:
                calculations["overdue_invoices"] = res.data

        if intent in {"outstanding_balance", "vendor_lookup", "vendor_reminder", "payment_approval"} or vendor_name:
            bal_res = tool_registry.execute(
                db,
                "finance_agent",
                "calculate_outstanding_balance",
                {
                    "vendor_name": vendor_name,
                    "invoice_number": entities.get("invoice_number"),
                },
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(bal_res.model_dump())
            if bal_res.success and bal_res.data:
                calculations["outstanding_balance"] = bal_res.data

        if intent == "duplicate_detection" or "duplicate" in req.lower():
            dup_res = tool_registry.execute(
                db,
                "finance_agent",
                "detect_duplicate_invoices",
                {"vendor_name": vendor_name},
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(dup_res.model_dump())
            if dup_res.success and dup_res.data:
                calculations["duplicate_invoices"] = dup_res.data

        if intent == "financial_summary" or "summary" in req.lower() or "overview" in req.lower():
            sum_res = tool_registry.execute(
                db,
                "finance_agent",
                "generate_financial_summary",
                {"currency": currency},
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(sum_res.model_dump())
            if sum_res.success and sum_res.data:
                calculations["financial_summary"] = sum_res.data

        if intent == "multi_source_reconciliation_query":
            msr_data: dict[str, Any] = {}
            run_res = tool_registry.execute(
                db,
                "finance_agent",
                "get_latest_reconciliation_summary",
                {},
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(run_res.model_dump())
            if run_res.success and run_res.data:
                msr_data["run"] = run_res.data.get("run")

            unres_res = tool_registry.execute(
                db,
                "finance_agent",
                "query_canonical_transactions",
                {"status": "UNRESOLVED", "limit": 10},
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(unres_res.model_dump())
            if unres_res.success and unres_res.data:
                msr_data["unresolved_transactions"] = unres_res.data.get("transactions", [])

            exc_res = tool_registry.execute(
                db,
                "finance_agent",
                "query_reconciliation_exceptions",
                {"limit": 10},
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(exc_res.model_dump())
            if exc_res.success and exc_res.data:
                msr_data["exceptions"] = exc_res.data.get("exceptions", [])

            sup_res = tool_registry.execute(
                db,
                "finance_agent",
                "query_superseded_proposals",
                {"limit": 10},
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(sup_res.model_dump())
            if sup_res.success and sup_res.data:
                msr_data["superseded"] = sup_res.data.get("proposals", [])

            calculations["multi_source_reconciliation"] = msr_data

        if not calculations and intent in {"invoice_lookup", "general_query"}:
            bal_res = tool_registry.execute(
                db,
                "finance_agent",
                "calculate_outstanding_balance",
                {"invoice_number": entities.get("invoice_number")},
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(bal_res.model_dump())
            if bal_res.success and bal_res.data:
                calculations["outstanding_balance"] = bal_res.data

        exec_row.output_summary = f"Calculated: {', '.join(calculations.keys()) or 'none'}"

    return {
        "financial_calculations": calculations,
        "tool_execution_logs": tool_logs,
        "agent_results": {"finance_agent": {"calculated_keys": list(calculations.keys())}},
        "timeline": [
            make_timeline_event(
                "Finance Agent",
                "Executing deterministic Decimal calculations",
                "completed",
                f"Computed {', '.join(calculations.keys()) or 'metrics'}",
            )
        ],
    }
