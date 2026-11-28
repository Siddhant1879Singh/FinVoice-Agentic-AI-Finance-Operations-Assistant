"""Vendor CRUD and exposure aggregation API routes."""

from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.routes.invoices import compute_invoice_financials
from app.core.errors import ResourceNotFoundError
from app.core.security import get_current_user
from app.database.models import Invoice, User, Vendor
from app.database.session import get_db
from app.schemas.finance import PaginatedMeta, PaginatedVendorsResponse, VendorDetailResponse

router = APIRouter(prefix="/api/vendors", tags=["Vendors"])


def _build_vendor_detail(vendor: Vendor) -> VendorDetailResponse:
    outstanding_inr = Decimal("0.00")
    outstanding_usd = Decimal("0.00")
    paid_inr = Decimal("0.00")
    paid_usd = Decimal("0.00")
    overdue_count = 0

    for inv in vendor.invoices:
        paid, outstanding, days_overdue = compute_invoice_financials(inv)
        if inv.currency == "USD":
            outstanding_usd += outstanding
            paid_usd += paid
        else:
            outstanding_inr += outstanding
            paid_inr += paid
        if days_overdue > 0 and outstanding > Decimal("0.00"):
            overdue_count += 1

    return VendorDetailResponse(
        id=vendor.id,
        name=vendor.name,
        email=vendor.email,
        contact_person=vendor.contact_person,
        tax_identifier=vendor.tax_identifier,
        address=vendor.address,
        status=vendor.status,
        created_at=vendor.created_at,
        outstanding_balance_inr=outstanding_inr.quantize(Decimal("0.01")),
        outstanding_balance_usd=outstanding_usd.quantize(Decimal("0.01")),
        overdue_invoice_count=overdue_count,
        total_invoices=len(vendor.invoices),
        total_paid_inr=paid_inr.quantize(Decimal("0.01")),
        total_paid_usd=paid_usd.quantize(Decimal("0.01")),
    )


@router.get("", response_model=PaginatedVendorsResponse)
def list_vendors(
    search: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    """List vendors with deterministic outstanding balance and overdue metrics."""
    stmt = select(Vendor).options(joinedload(Vendor.invoices).joinedload(Invoice.payments))
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Vendor.name.ilike(pattern),
                Vendor.contact_person.ilike(pattern),
                Vendor.email.ilike(pattern),
            )
        )
    if status_filter:
        stmt = stmt.where(Vendor.status == status_filter)

    vendors = db.execute(stmt.order_by(Vendor.name.asc())).unique().scalars().all()
    total = len(vendors)
    start = (page - 1) * page_size
    items = [_build_vendor_detail(v) for v in vendors[start : start + page_size]]
    return PaginatedVendorsResponse(
        items=items,
        meta=PaginatedMeta(total=total, page=page, page_size=page_size),
    )


@router.get("/{vendor_id}", response_model=VendorDetailResponse)
def get_vendor(
    vendor_id: str,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    """Get vendor profile and financial exposure."""
    vendor = (
        db.execute(
            select(Vendor)
            .where(or_(Vendor.id == vendor_id, Vendor.name.ilike(vendor_id)))
            .options(joinedload(Vendor.invoices).joinedload(Invoice.payments))
        )
        .unique()
        .scalar_one_or_none()
    )
    if not vendor:
        raise ResourceNotFoundError("Vendor", vendor_id)
    return _build_vendor_detail(vendor)
