"""Compliance Agent: deterministic RBAC, approval limit checks, and HITL approval requests."""

from decimal import Decimal
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.agents.observability import make_timeline_event, track_agent_execution
from app.agents.state import FinVoiceState
from app.api.routes.invoices import compute_invoice_financials
from app.database.models import Invoice
from app.services.policy_engine import can_request_operation, evaluate_payment_compliance
from app.tools import tool_registry


def run_compliance_agent(state: FinVoiceState, db: Session) -> dict[str, Any]:
    intent = state.get("detected_intent", "general_query")
    entities = state.get("extracted_entities", {})
    user_role = state.get("user_role", "finance_analyst")
    user_id = state.get("user_id")
    conv_id = state.get("conversation_id")
    ctx = {"user_id": user_id, "user_role": user_role, "conversation_id": conv_id}

    tool_logs: list[dict[str, Any]] = []
    compliance_report: dict[str, Any] = {"role": user_role, "checks_passed": True, "flags": []}
    approval_req: dict[str, Any] | None = state.get("approval_request")

    with track_agent_execution(
        db,
        conversation_id=conv_id,
        agent_name="compliance_agent",
        task=f"Validate policies and permissions for '{intent}'",
        input_summary=state.get("user_request", ""),
        retry_count=state.get("retry_count", 0),
    ) as exec_row:
        if intent == "payment_approval":
            if not can_request_operation(user_role, "execute_payment"):
                compliance_report["checks_passed"] = False
                compliance_report["reason"] = (
                    f"User role '{user_role}' is not authorized to initiate payment requests."
                )
                return {
                    "agent_results": {"compliance_agent": compliance_report},
                    "task_status": "blocked",
                    "errors": [compliance_report["reason"]],
                    "timeline": [
                        make_timeline_event(
                            "Compliance Agent",
                            "Checking payment authorization",
                            "blocked",
                            compliance_report["reason"],
                        )
                    ],
                }

            inv_num = entities.get("invoice_number")
            if not inv_num:
                compliance_report["checks_passed"] = False
                compliance_report["reason"] = "Missing invoice number for payment approval."
            else:
                inv = (
                    db.execute(
                        select(Invoice)
                        .where(or_(Invoice.invoice_number == inv_num, Invoice.id == inv_num))
                        .options(joinedload(Invoice.vendor), joinedload(Invoice.payments))
                    )
                    .unique()
                    .scalars()
                    .first()
                )
                if not inv:
                    compliance_report["checks_passed"] = False
                    compliance_report["reason"] = f"Invoice {inv_num} not found."
                else:
                    _, outstanding, _ = compute_invoice_financials(inv)
                    policy_eval = evaluate_payment_compliance(inv, outstanding, user_role)
                    compliance_report["policy_evaluation"] = {
                        "allowed": policy_eval.allowed,
                        "requires_approval": policy_eval.requires_approval,
                        "required_approver_roles": list(policy_eval.required_approver_roles),
                        "flags": list(policy_eval.flags),
                        "reason": policy_eval.reason,
                    }
                    if not policy_eval.allowed:
                        compliance_report["checks_passed"] = False
                        compliance_report["reason"] = policy_eval.reason
                    elif policy_eval.requires_approval:
                        req_res = tool_registry.execute(
                            db,
                            "compliance_agent",
                            "request_approval",
                            {
                                "operation_type": "execute_payment",
                                "resource_type": "invoice",
                                "resource_id": inv.id,
                                "payload": {
                                    "invoice_id": inv.id,
                                    "invoice_number": inv.invoice_number,
                                    "vendor_name": inv.vendor.name if inv.vendor else inv.vendor_id,
                                    "amount": str(outstanding),
                                    "currency": inv.currency,
                                    "provider": "simulator",
                                },
                                "conversation_id": conv_id,
                            },
                            context=ctx,
                            execution_id=exec_row.id,
                        )
                        tool_logs.append(req_res.model_dump())
                        if req_res.success and req_res.data:
                            approval_req = {
                                "approval_id": req_res.data["approval_id"],
                                "operation_type": "execute_payment",
                                "status": req_res.data["approval_status"],
                                "invoice_number": inv.invoice_number,
                                "vendor_name": inv.vendor.name if inv.vendor else inv.vendor_id,
                                "amount": str(outstanding),
                                "currency": inv.currency,
                                "required_roles": list(policy_eval.required_approver_roles),
                                "note": "Simulated payment provider only — requires explicit human approval.",
                            }

        elif intent == "vendor_reminder":
            if not can_request_operation(user_role, "send_email"):
                compliance_report["checks_passed"] = False
                compliance_report["reason"] = f"Role '{user_role}' cannot initiate vendor email reminders."

        exec_row.output_summary = (
            f"Passed={compliance_report['checks_passed']}; Approval={bool(approval_req)}"
        )

    status = "awaiting_approval" if approval_req else ("blocked" if not compliance_report["checks_passed"] else "running")
    return {
        "agent_results": {"compliance_agent": compliance_report},
        "approval_request": approval_req,
        "task_status": status,
        "tool_execution_logs": tool_logs,
        "timeline": [
            make_timeline_event(
                "Compliance Agent",
                "Checking RBAC & financial approval policy",
                "awaiting_approval" if approval_req else ("blocked" if status == "blocked" else "completed"),
                compliance_report.get("reason") or "Policy checks completed",
            )
        ],
    }
