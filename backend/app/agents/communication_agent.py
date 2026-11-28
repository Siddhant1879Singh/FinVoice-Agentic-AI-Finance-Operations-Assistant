"""Communication Agent: drafts vendor reminders and creates HITL approval requests before sending."""

from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.agents.observability import make_timeline_event, track_agent_execution
from app.agents.state import FinVoiceState
from app.services.policy_engine import can_request_operation
from app.tools import tool_registry


def run_communication_agent(state: FinVoiceState, db: Session) -> dict[str, Any]:
    conv_id = state.get("conversation_id")
    user_role = state.get("user_role", "finance_analyst")
    ctx = {
        "user_id": state.get("user_id"),
        "user_role": user_role,
        "conversation_id": conv_id,
    }

    if not can_request_operation(user_role, "send_email"):
        msg = f"Role '{user_role}' is not authorized to draft/request vendor emails."
        return {
            "task_status": "blocked",
            "errors": [msg],
            "timeline": [make_timeline_event("Communication Agent", "Drafting vendor email", "blocked", msg)],
        }

    retrieved = state.get("retrieved_records", {})
    calcs = state.get("financial_calculations", {})
    vendor = retrieved.get("vendor") or {}
    overdue_data = calcs.get("overdue_invoices") or {}
    overdue_list = overdue_data.get("invoices") or []

    vendor_name = vendor.get("name") or state.get("extracted_entities", {}).get("vendor_name") or "Vendor"
    recipient_email = vendor.get("email") or "accounts@vendor.example"
    vendor_id = vendor.get("id") or "unknown"

    invoice_numbers = [inv["invoice_number"] for inv in overdue_list]
    invoice_ids = [inv["id"] for inv in overdue_list]
    total_outstanding = Decimal("0.00")
    currency = "INR"
    if overdue_list:
        currency = overdue_list[0].get("currency", "INR")
        total_outstanding = sum((Decimal(inv["outstanding_amount"]) for inv in overdue_list), Decimal("0.00"))
    elif calcs.get("outstanding_balance", {}).get("outstanding_by_currency"):
        bal_map = calcs["outstanding_balance"]["outstanding_by_currency"]
        currency, amt_str = next(iter(bal_map.items()))
        total_outstanding = Decimal(amt_str)

    tool_logs: list[dict[str, Any]] = []
    with track_agent_execution(
        db,
        conversation_id=conv_id,
        agent_name="communication_agent",
        task=f"Draft reminder email for {vendor_name} & create approval request",
        input_summary=state.get("user_request", ""),
        retry_count=state.get("retry_count", 0),
    ) as exec_row:
        draft_res = tool_registry.execute(
            db,
            "communication_agent",
            "draft_email",
            {
                "recipient_email": recipient_email,
                "vendor_name": vendor_name,
                "invoice_numbers": invoice_numbers,
                "total_outstanding": str(total_outstanding.quantize(Decimal("0.01"))),
                "currency": currency,
            },
            context=ctx,
            execution_id=exec_row.id,
        )
        tool_logs.append(draft_res.model_dump())

        approval_payload = {
            "recipient_email": recipient_email,
            "vendor_id": vendor_id,
            "vendor_name": vendor_name,
            "subject": draft_res.data["subject"] if draft_res.data else "Payment Reminder",
            "body": draft_res.data["body"] if draft_res.data else "",
            "invoice_ids": invoice_ids,
            "invoice_numbers": invoice_numbers,
            "total_outstanding": str(total_outstanding.quantize(Decimal("0.01"))),
            "currency": currency,
        }

        app_res = tool_registry.execute(
            db,
            "communication_agent",
            "request_approval",
            {
                "operation_type": "send_email",
                "resource_type": "vendor",
                "resource_id": vendor_id,
                "payload": approval_payload,
                "conversation_id": conv_id,
            },
            context=ctx,
            execution_id=exec_row.id,
        )
        tool_logs.append(app_res.model_dump())
        exec_row.output_summary = f"Drafted email to {recipient_email}; approval pending."

    approval_req = None
    if app_res.success and app_res.data:
        approval_req = {
            "approval_id": app_res.data["approval_id"],
            "operation_type": "send_email",
            "status": app_res.data["approval_status"],
            "recipient_email": recipient_email,
            "vendor_name": vendor_name,
            "subject": approval_payload["subject"],
            "body": approval_payload["body"],
            "invoice_numbers": invoice_numbers,
        }

    return {
        "agent_results": {
            "communication_agent": {
                "draft": draft_res.data,
                "approval_id": approval_req["approval_id"] if approval_req else None,
            }
        },
        "approval_request": approval_req,
        "task_status": "awaiting_approval" if approval_req else "completed",
        "tool_execution_logs": tool_logs,
        "timeline": [
            make_timeline_event(
                "Communication Agent",
                f"Drafting payment reminder for {vendor_name}",
                "completed",
                f"Draft ready for {recipient_email}",
            ),
            make_timeline_event(
                "Human Approval",
                "Awaiting confirmation to send email",
                "awaiting_approval",
                f"Approval ID: {approval_req['approval_id']}" if approval_req else "",
            ),
        ],
    }
