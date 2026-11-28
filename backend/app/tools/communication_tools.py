"""Email drafting and approval-gated sending tools."""

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from app.core.errors import ApprovalRequiredError, PermissionDeniedError
from app.database.models import Approval, AuditLog
from app.services.email_provider import get_email_provider
from app.tools.base import RegisteredTool, tool_registry


class DraftEmailInput(BaseModel):
    recipient_email: EmailStr
    vendor_name: str
    invoice_numbers: list[str]
    total_outstanding: str
    currency: str = "INR"
    tone: str = "professional"
    purpose: str = "payment_reminder"


class DraftEmailOutput(BaseModel):
    recipient_email: str
    subject: str
    body: str
    requires_approval: bool = True


def handle_draft_email(_db: Session, params: DraftEmailInput, _ctx: dict[str, Any]) -> DraftEmailOutput:
    inv_list = ", ".join(params.invoice_numbers) if params.invoice_numbers else "pending invoices"
    subject = f"Payment Reminder: Overdue Invoice(s) {inv_list} ({params.currency} {params.total_outstanding})"
    body = (
        f"Dear {params.vendor_name} Accounts Team,\n\n"
        f"We are writing to follow up regarding outstanding balance of {params.currency} {params.total_outstanding} "
        f"for invoice(s): {inv_list}.\n\n"
        "Please confirm the remittance status or share an updated payment/credit schedule at your earliest convenience.\n\n"
        "Regards,\nFinVoice Finance Operations"
    )
    return DraftEmailOutput(
        recipient_email=str(params.recipient_email),
        subject=subject,
        body=body,
        requires_approval=True,
    )


class SendEmailInput(BaseModel):
    recipient_email: EmailStr
    subject: str
    body: str
    approval_id: str
    vendor_id: str | None = None
    invoice_ids: list[str] = []


class SendEmailOutput(BaseModel):
    email_id: str
    recipient_email: str
    subject: str
    status: str
    provider: str


def handle_send_email(db: Session, params: SendEmailInput, ctx: dict[str, Any]) -> SendEmailOutput:
    approval = db.get(Approval, params.approval_id)
    if not approval:
        raise ApprovalRequiredError("Valid approval record is required before sending email.", params.approval_id)
    if approval.operation_type != "send_email":
        raise PermissionDeniedError("Approval token is not bound to send_email operation.")
    if approval.approval_status != "approved":
        raise ApprovalRequiredError(
            f"Approval {approval.id} status is '{approval.approval_status}', not 'approved'.",
            approval.id,
        )
    exp = approval.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        approval.approval_status = "expired"
        db.flush()
        raise ApprovalRequiredError("Approval has expired and cannot be reused.", approval.id)

    # Verify payload binding
    if approval.payload.get("recipient_email") != str(params.recipient_email):
        raise PermissionDeniedError("Approval payload mismatch: recipient_email altered.")

    provider = get_email_provider()
    res = provider.send(
        db,
        recipient_email=str(params.recipient_email),
        subject=params.subject,
        body=params.body,
        vendor_id=params.vendor_id,
        invoice_ids=params.invoice_ids,
        approval_id=approval.id,
        idempotency_key=f"email:{approval.id}",
    )
    db.add(
        AuditLog(
            user_id=ctx.get("user_id"),
            action="email_sent_simulated",
            resource_type="simulated_email",
            resource_id=res.email_id,
            details={"approval_id": approval.id, "recipient": res.recipient_email, "subject": res.subject},
        )
    )
    db.flush()

    return SendEmailOutput(
        email_id=res.email_id,
        recipient_email=res.recipient_email,
        subject=res.subject,
        status=res.status,
        provider=res.provider,
    )


def register_communication_tools() -> None:
    tool_registry.register(
        RegisteredTool(
            name="draft_email",
            description="Draft a professional vendor payment reminder or clarification email.",
            is_write=False,
            input_schema=DraftEmailInput,
            output_schema=DraftEmailOutput,
            handler=handle_draft_email,
        )
    )
    tool_registry.register(
        RegisteredTool(
            name="send_email",
            description="Send an email through the configured provider ONLY after verified human approval.",
            is_write=True,
            input_schema=SendEmailInput,
            output_schema=SendEmailOutput,
            handler=handle_send_email,
        )
    )
