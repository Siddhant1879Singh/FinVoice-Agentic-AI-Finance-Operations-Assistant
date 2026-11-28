"""Invoice Intelligence Agent: coordinates OCR data and three-way PO/GRN reconciliation."""

from typing import Any

from sqlalchemy.orm import Session

from app.agents.observability import make_timeline_event, track_agent_execution
from app.agents.state import FinVoiceState
from app.tools import tool_registry


def run_invoice_agent(state: FinVoiceState, db: Session) -> dict[str, Any]:
    conv_id = state.get("conversation_id")
    entities = state.get("extracted_entities", {})
    uploaded_doc = state.get("uploaded_document_data")
    ctx = {
        "user_id": state.get("user_id"),
        "user_role": state.get("user_role", "finance_analyst"),
        "conversation_id": conv_id,
    }

    tool_logs: list[dict[str, Any]] = []
    report: dict[str, Any] = {}

    with track_agent_execution(
        db,
        conversation_id=conv_id,
        agent_name="invoice_agent",
        task="Perform invoice intelligence and 3-way PO/GRN reconciliation",
        input_summary=state.get("user_request", ""),
        retry_count=state.get("retry_count", 0),
    ) as exec_row:
        inv_num = entities.get("invoice_number") or (uploaded_doc or {}).get("invoice_number")
        po_num = entities.get("po_number") or (uploaded_doc or {}).get("po_number")

        if inv_num:
            rec_res = tool_registry.execute(
                db,
                "invoice_agent",
                "reconcile_invoice",
                {
                    "invoice_id_or_number": inv_num,
                    "po_number_override": po_num,
                    "persist_record": True,
                },
                context=ctx,
                execution_id=exec_row.id,
            )
            tool_logs.append(rec_res.model_dump())
            if rec_res.success and rec_res.data:
                report["reconciliation"] = rec_res.data

        dup_res = tool_registry.execute(
            db,
            "invoice_agent",
            "detect_duplicate_invoices",
            {"vendor_name": entities.get("vendor_name")},
            context=ctx,
            execution_id=exec_row.id,
        )
        tool_logs.append(dup_res.model_dump())
        if dup_res.success and dup_res.data:
            report["duplicates"] = dup_res.data

        exec_row.output_summary = f"Reconciled={bool(report.get('reconciliation'))}"

    return {
        "agent_results": {"invoice_agent": report},
        "financial_calculations": {"reconciliation": report.get("reconciliation")} if report.get("reconciliation") else {},
        "tool_execution_logs": tool_logs,
        "timeline": [
            make_timeline_event(
                "Invoice Intelligence Agent",
                "Running 3-way PO & Goods Receipt matching",
                "completed",
                report.get("reconciliation", {}).get("summary", "Completed invoice check"),
            )
        ],
    }
