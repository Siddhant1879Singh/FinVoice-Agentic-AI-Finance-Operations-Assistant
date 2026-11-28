"""Payment listing and payment approval request routes."""

from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.routes.invoices import compute_invoice_financials
from app.core.errors import FinVoiceError, ResourceNotFoundError
from app.core.security import UserRole, get_current_user, require_roles
from app.database.models import Invoice, Payment, User
from app.database.session import get_db
from app.schemas.finance import (
    ApprovalResponse,
    PaginatedMeta,
    PaginatedPaymentsResponse,
    PaymentApprovalRequest,
    PaymentSchema,
)
from app.services.approval_service import create_payment_approval_request

router = APIRouter(prefix="/api/payments", tags=["Payments"])


@router.get("", response_model=PaginatedPaymentsResponse)
def list_payments(
    invoice_id: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    stmt = select(Payment)
    if invoice_id:
        stmt = stmt.where(Payment.invoice_id == invoice_id)
    payments = db.execute(stmt.order_by(Payment.payment_date.desc())).scalars().all()
    total = len(payments)
    start = (page - 1) * page_size
    return PaginatedPaymentsResponse(
        items=[PaymentSchema.model_validate(p) for p in payments[start : start + page_size]],
        meta=PaginatedMeta(total=total, page=page, page_size=page_size),
    )


@router.get("/{payment_id}", response_model=PaymentSchema)
def get_payment(
    payment_id: str,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    payment = db.get(Payment, payment_id)
    if not payment:
        raise ResourceNotFoundError("Payment", payment_id)
    return PaymentSchema.model_validate(payment)


@router.post("/{invoice_id}/request-approval", response_model=ApprovalResponse)
def request_payment_approval(
    invoice_id: str,
    body: PaymentApprovalRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.FINANCE_MANAGER, UserRole.FINANCE_ANALYST)
    ),
):
    """Create an explicit human approval request to pay an invoice (simulated provider)."""
    invoice = (
        db.execute(
            select(Invoice)
            .where(or_(Invoice.id == invoice_id, Invoice.invoice_number == invoice_id))
            .options(joinedload(Invoice.vendor), joinedload(Invoice.payments))
        )
        .unique()
        .scalar_one_or_none()
    )
    if not invoice:
        raise ResourceNotFoundError("Invoice", invoice_id)

    _, outstanding, _ = compute_invoice_financials(invoice)
    if outstanding <= Decimal("0.00"):
        raise FinVoiceError("Invoice has no remaining outstanding balance.", code="ALREADY_PAID", status_code=409)

    req_amount = body.amount if (body and body.amount is not None) else outstanding
    approval = create_payment_approval_request(
        db,
        invoice=invoice,
        amount=req_amount,
        requester=current_user,
        note=body.note if body else None,
    )
    db.commit()
    db.refresh(approval)
    return ApprovalResponse(
        id=approval.id,
        requested_by=approval.requested_by,
        requester_name=current_user.name,
        operation_type=approval.operation_type,
        resource_type=approval.resource_type,
        resource_id=approval.resource_id,
        payload=approval.payload,
        approval_status=approval.approval_status,
        approved_by=approval.approved_by,
        resolution_note=approval.resolution_note,
        expires_at=approval.expires_at,
        resolved_at=approval.resolved_at,
        created_at=approval.created_at,
    )
