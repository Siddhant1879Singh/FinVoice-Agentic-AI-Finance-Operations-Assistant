"""Invoice CRUD, OCR upload, and three-way reconciliation routes."""

from datetime import date
from decimal import Decimal
import io
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import ResourceNotFoundError
from app.core.security import UserRole, get_current_user, require_roles
from app.database.models import Invoice, User, Vendor
from app.database.session import get_db
from app.ocr.processor import process_uploaded_invoice
from app.schemas.finance import InvoiceDetailResponse, InvoiceListItem, PaginatedInvoicesResponse, PaginatedMeta
from app.services.finance_utils import compute_invoice_financials
from app.services.storage import get_storage_provider, sanitize_filename
from app.tools.procurement_tools import run_three_way_reconciliation

router = APIRouter(prefix="/api/invoices", tags=["Invoices"])


def serialize_invoice_item(invoice: Invoice) -> InvoiceListItem:
    paid, outstanding, days_overdue = compute_invoice_financials(invoice)
    return InvoiceListItem(
        id=invoice.id,
        invoice_number=invoice.invoice_number,
        vendor_id=invoice.vendor_id,
        vendor_name=invoice.vendor.name if invoice.vendor else "Unknown Vendor",
        invoice_date=invoice.invoice_date,
        due_date=invoice.due_date,
        total_amount=Decimal(str(invoice.total_amount)).quantize(Decimal("0.01")),
        tax_amount=Decimal(str(invoice.tax_amount)).quantize(Decimal("0.01")),
        paid_amount=paid,
        outstanding_amount=outstanding,
        days_overdue=days_overdue,
        currency=invoice.currency,
        status=invoice.status,
        reconciliation_status=invoice.reconciliation_status,
        po_number=invoice.po_number,
    )


@router.get("", response_model=PaginatedInvoicesResponse)
def list_invoices(
    search: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    currency: str | None = Query(default=None),
    vendor_id: str | None = Query(default=None),
    min_days_overdue: int | None = Query(default=None, ge=0),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    stmt = select(Invoice).join(Vendor).options(joinedload(Invoice.vendor), joinedload(Invoice.payments))
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Invoice.invoice_number.ilike(pattern),
                Vendor.name.ilike(pattern),
                Invoice.po_number.ilike(pattern),
            )
        )
    if status_filter:
        stmt = stmt.where(Invoice.status == status_filter)
    if currency:
        stmt = stmt.where(Invoice.currency == currency.upper())
    if vendor_id:
        stmt = stmt.where(Invoice.vendor_id == vendor_id)

    all_matching = db.execute(stmt.order_by(Invoice.due_date.asc())).unique().scalars().all()
    items = [serialize_invoice_item(inv) for inv in all_matching]
    if min_days_overdue is not None:
        items = [item for item in items if item.days_overdue >= min_days_overdue]

    total = len(items)
    start = (page - 1) * page_size
    paged = items[start : start + page_size]
    return PaginatedInvoicesResponse(
        items=paged,
        meta=PaginatedMeta(total=total, page=page, page_size=page_size),
    )


@router.post("/upload")
async def upload_invoice(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.FINANCE_MANAGER, UserRole.FINANCE_ANALYST)
    ),
):
    file_bytes = await file.read()
    res = process_uploaded_invoice(
        db,
        file_bytes=file_bytes,
        filename=file.filename or "invoice.pdf",
        user_id=current_user.id,
    )
    db.commit()
    return res


@router.post("/{invoice_id}/reconcile")
def reconcile_invoice_endpoint(
    invoice_id: str,
    po_number: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.FINANCE_MANAGER, UserRole.FINANCE_ANALYST)
    ),
):
    inv = (
        db.execute(
            select(Invoice)
            .where(or_(Invoice.id == invoice_id, Invoice.invoice_number == invoice_id))
            .options(joinedload(Invoice.line_items), joinedload(Invoice.vendor))
        )
        .unique()
        .scalar_one_or_none()
    )
    if not inv:
        raise ResourceNotFoundError("Invoice", invoice_id)
    recon = run_three_way_reconciliation(db, inv, po_number_override=po_number, persist_record=True)
    db.commit()
    return recon.model_dump(mode="json")


@router.get("/{invoice_id}", response_model=InvoiceDetailResponse)
def get_invoice(
    invoice_id: str,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    inv = (
        db.execute(
            select(Invoice)
            .where(or_(Invoice.id == invoice_id, Invoice.invoice_number == invoice_id))
            .options(
                joinedload(Invoice.vendor),
                joinedload(Invoice.line_items),
                joinedload(Invoice.payments),
                joinedload(Invoice.reconciliations),
            )
        )
        .unique()
        .scalars()
        .first()
    )
    if not inv:
        raise ResourceNotFoundError("Invoice", invoice_id)

    base = serialize_invoice_item(inv)
    return InvoiceDetailResponse(
        **base.model_dump(),
        document_path=inv.document_path,
        notes=inv.notes,
        line_items=inv.line_items,
        payments=inv.payments,
        reconciliations=inv.reconciliations,
    )


@router.get("/{invoice_id}/document")
def download_invoice_document(
    invoice_id: str,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    """Download the stored invoice document from durable object storage or local disk."""
    inv = db.scalar(select(Invoice).where(or_(Invoice.id == invoice_id, Invoice.invoice_number == invoice_id)))
    if not inv:
        raise ResourceNotFoundError("Invoice", invoice_id)
    if not inv.document_path:
        raise HTTPException(status_code=404, detail="No document is attached to this invoice.")

    doc_ref = inv.document_path
    try:
        if Path(doc_ref).is_file():
            content = Path(doc_ref).read_bytes()
        else:
            content = get_storage_provider().read(doc_ref)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Stored invoice document could not be found.") from exc

    filename = sanitize_filename(Path(doc_ref).name)
    media_type = "application/pdf" if filename.lower().endswith(".pdf") else "application/octet-stream"
    return StreamingResponse(
        io.BytesIO(content),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
