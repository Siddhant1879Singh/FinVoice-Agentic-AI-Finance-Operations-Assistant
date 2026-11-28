"""Human-in-the-loop approval service: payload binding, expiration, RBAC, resumption, and audit."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import FinVoiceError, PermissionDeniedError, ResourceNotFoundError
from app.database.models import Approval, AuditLog, Invoice, Message, User
from app.services.payment_provider import get_payment_provider
from app.services.policy_engine import can_approve_operation, evaluate_payment_compliance
from app.tools.communication_tools import SendEmailInput, handle_send_email
from app.tools.governance_tools import compute_payload_hash


def create_payment_approval_request(
    db: Session,
    *,
    invoice: Invoice,
    amount: Decimal,
    requester: User,
    note: str | None = None,
) -> Approval:
    """Create a payload-bound approval request for a simulated invoice payment."""
    policy = evaluate_payment_compliance(invoice, amount, requester.role)
    if not policy.allowed:
        raise PermissionDeniedError(policy.reason)

    payload = {
        "invoice_id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "vendor_name": invoice.vendor.name if invoice.vendor else invoice.vendor_id,
        "amount": str(amount.quantize(Decimal("0.01"))),
        "currency": invoice.currency,
        "provider": "simulator",
        "note": note or "",
    }
    payload_hash = compute_payload_hash("execute_payment", invoice.id, payload)
    settings = get_settings()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.approval_expiry_hours)
    idempotency_key = f"payreq:{invoice.id}:{payload_hash[:16]}:{int(datetime.now(timezone.utc).timestamp())}"

    approval = Approval(
        requested_by=requester.id,
        operation_type="execute_payment",
        resource_type="invoice",
        resource_id=invoice.id,
        payload=payload,
        payload_hash=payload_hash,
        idempotency_key=idempotency_key,
        approval_status="pending",
        expires_at=expires_at,
    )
    db.add(approval)
    db.flush()

    db.add(
        AuditLog(
            user_id=requester.id,
            action="payment_approval_requested",
            resource_type="approval",
            resource_id=approval.id,
            details=payload,
        )
    )
    db.flush()
    return approval


def approve_and_execute(
    db: Session,
    *,
    approval_id: str,
    approver: User,
    note: str | None = None,
) -> dict[str, Any]:
    """Verify RBAC, payload integrity, expiry, execute bound action atomically, and resume conversation."""
    approval = db.get(Approval, approval_id)
    if not approval:
        raise ResourceNotFoundError("Approval", approval_id)

    if approval.approval_status != "pending":
        raise FinVoiceError(
            f"Approval '{approval.id}' is already '{approval.approval_status}' and cannot be reused.",
            code="STALE_APPROVAL",
            status_code=409,
        )

    exp = approval.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        approval.approval_status = "expired"
        approval.resolved_at = datetime.now(timezone.utc)
        db.add(
            AuditLog(
                user_id=approver.id,
                action="approval_expired",
                resource_type="approval",
                resource_id=approval.id,
                details={"operation_type": approval.operation_type},
            )
        )
        db.flush()
        raise FinVoiceError(
            "Approval request has expired and cannot be executed.",
            code="APPROVAL_EXPIRED",
            status_code=409,
        )

    allowed, reason = can_approve_operation(approver.role, approval.operation_type, approval.payload)
    if not allowed:
        raise PermissionDeniedError(reason)

    # Verify payload integrity against tamper
    expected_hash = compute_payload_hash(approval.operation_type, approval.resource_id, approval.payload)
    if expected_hash != approval.payload_hash:
        approval.approval_status = "failed"
        db.flush()
        raise FinVoiceError(
            "Approval payload hash verification failed; operation aborted.",
            code="PAYLOAD_TAMPER_DETECTED",
            status_code=409,
        )

    approval.approval_status = "approved"
    approval.approved_by = approver.id
    approval.resolution_note = note
    approval.resolved_at = datetime.now(timezone.utc)
    db.flush()

    execution_result: dict[str, Any] = {}
    ctx = {"user_id": approver.id, "user_role": approver.role, "conversation_id": approval.conversation_id}

    try:
        if approval.operation_type == "send_email":
            email_out = handle_send_email(
                db,
                SendEmailInput(
                    recipient_email=approval.payload["recipient_email"],
                    subject=approval.payload["subject"],
                    body=approval.payload["body"],
                    approval_id=approval.id,
                    vendor_id=approval.payload.get("vendor_id"),
                    invoice_ids=approval.payload.get("invoice_ids", []),
                ),
                ctx,
            )
            execution_result = email_out.model_dump(mode="json")

        elif approval.operation_type == "execute_payment":
            provider = get_payment_provider()
            pay_res = provider.execute_payment(
                db,
                invoice_id=approval.payload["invoice_id"],
                amount=Decimal(str(approval.payload["amount"])),
                idempotency_key=f"approval:{approval.id}",
            )
            execution_result = {
                "payment_id": pay_res.payment_id,
                "invoice_id": pay_res.invoice_id,
                "invoice_number": pay_res.invoice_number,
                "amount": str(pay_res.amount),
                "currency": pay_res.currency,
                "transaction_reference": pay_res.transaction_reference,
                "invoice_status": pay_res.invoice_status,
                "provider": pay_res.provider,
                "is_simulated": pay_res.is_simulated,
                "notice": "Simulated payment recorded. This is not a real bank transfer.",
            }

        elif approval.operation_type == "invoice_status_change":
            inv = db.get(Invoice, approval.resource_id)
            if not inv:
                raise ResourceNotFoundError("Invoice", approval.resource_id)
            inv.status = approval.payload["new_status"]
            execution_result = {"invoice_id": inv.id, "new_status": inv.status}

        db.add(
            AuditLog(
                user_id=approver.id,
                action="approval_approved_and_executed",
                resource_type="approval",
                resource_id=approval.id,
                details={"operation_type": approval.operation_type, "result": execution_result},
            )
        )

        # Resume linked conversation with an assistant message
        if approval.conversation_id:
            db.add(
                Message(
                    conversation_id=approval.conversation_id,
                    role="assistant",
                    content=(
                        f"Approval `{approval.id}` approved by {approver.name}. "
                        f"Operation `{approval.operation_type}` executed: {execution_result}"
                    ),
                    metadata_json={"approval_id": approval.id, "execution_result": execution_result},
                )
            )
        db.flush()
    except Exception as exc:
        approval.approval_status = "failed"
        approval.resolution_note = f"Execution failed: {exc}"
        db.flush()
        raise

    return {
        "approval_id": approval.id,
        "approval_status": approval.approval_status,
        "operation_type": approval.operation_type,
        "execution_result": execution_result,
    }


def reject_approval(
    db: Session,
    *,
    approval_id: str,
    approver: User,
    note: str | None = None,
) -> Approval:
    approval = db.get(Approval, approval_id)
    if not approval:
        raise ResourceNotFoundError("Approval", approval_id)
    if approval.approval_status != "pending":
        raise FinVoiceError(
            f"Approval '{approval.id}' is already '{approval.approval_status}'.",
            code="STALE_APPROVAL",
            status_code=409,
        )

    allowed, reason = can_approve_operation(approver.role, approval.operation_type, approval.payload)
    if not allowed:
        raise PermissionDeniedError(reason)

    approval.approval_status = "rejected"
    approval.approved_by = approver.id
    approval.resolution_note = note or "Rejected by reviewer"
    approval.resolved_at = datetime.now(timezone.utc)
    db.add(
        AuditLog(
            user_id=approver.id,
            action="approval_rejected",
            resource_type="approval",
            resource_id=approval.id,
            details={"operation_type": approval.operation_type, "note": approval.resolution_note},
        )
    )
    if approval.conversation_id:
        db.add(
            Message(
                conversation_id=approval.conversation_id,
                role="assistant",
                content=f"Approval `{approval.id}` was rejected by {approver.name}. No action was executed.",
                metadata_json={"approval_id": approval.id, "status": "rejected"},
            )
        )
    db.flush()
    return approval
