"""Invoice lookup, overdue analysis, balance calculation, and duplicate detection tools."""

from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field
from rapidfuzz import fuzz
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.services.finance_utils import compute_invoice_financials
from app.core.errors import ResourceNotFoundError
from app.database.models import Invoice, Vendor
from app.tools.base import RegisteredTool, tool_registry


class SearchInvoicesInput(BaseModel):
    query: str | None = None
    vendor_name: str | None = None
    status: str | None = None
    currency: str | None = None
    limit: int = Field(default=25, ge=1, le=100)


class InvoiceSummaryItem(BaseModel):
    id: str
    invoice_number: str
    vendor_id: str
    vendor_name: str
    invoice_date: str
    due_date: str
    total_amount: str
    paid_amount: str
    outstanding_amount: str
    days_overdue: int
    currency: str
    status: str
    reconciliation_status: str
    po_number: str | None = None


class SearchInvoicesOutput(BaseModel):
    count: int
    invoices: list[InvoiceSummaryItem]


def _serialize_summary(inv: Invoice, as_of: date | None = None) -> InvoiceSummaryItem:
    paid, outstanding, days_overdue = compute_invoice_financials(inv, as_of=as_of)
    return InvoiceSummaryItem(
        id=inv.id,
        invoice_number=inv.invoice_number,
        vendor_id=inv.vendor_id,
        vendor_name=inv.vendor.name if inv.vendor else "Unknown",
        invoice_date=inv.invoice_date.isoformat(),
        due_date=inv.due_date.isoformat(),
        total_amount=str(Decimal(str(inv.total_amount)).quantize(Decimal("0.01"))),
        paid_amount=str(paid),
        outstanding_amount=str(outstanding),
        days_overdue=days_overdue,
        currency=inv.currency,
        status=inv.status,
        reconciliation_status=inv.reconciliation_status,
        po_number=inv.po_number,
    )


def handle_search_invoices(db: Session, params: SearchInvoicesInput, _ctx: dict[str, Any]) -> SearchInvoicesOutput:
    stmt = select(Invoice).join(Vendor).options(joinedload(Invoice.vendor), joinedload(Invoice.payments))
    if params.query:
        pat = f"%{params.query.strip()}%"
        stmt = stmt.where(
            or_(
                Invoice.invoice_number.ilike(pat),
                Vendor.name.ilike(pat),
                Invoice.po_number.ilike(pat),
            )
        )
    if params.vendor_name:
        stmt = stmt.where(Vendor.name.ilike(f"%{params.vendor_name.strip()}%"))
    if params.status:
        stmt = stmt.where(Invoice.status == params.status.lower())
    if params.currency:
        stmt = stmt.where(Invoice.currency == params.currency.upper())

    rows = db.execute(stmt.order_by(Invoice.due_date.asc()).limit(params.limit)).unique().scalars().all()
    return SearchInvoicesOutput(count=len(rows), invoices=[_serialize_summary(r) for r in rows])


class GetInvoiceDetailsInput(BaseModel):
    invoice_id_or_number: str


class GetInvoiceDetailsOutput(BaseModel):
    invoice: InvoiceSummaryItem
    tax_amount: str
    vendor_email: str
    line_items: list[dict[str, Any]]
    payments: list[dict[str, Any]]
    notes: str | None = None


def handle_get_invoice_details(
    db: Session, params: GetInvoiceDetailsInput, _ctx: dict[str, Any]
) -> GetInvoiceDetailsOutput:
    inv = (
        db.execute(
            select(Invoice)
            .where(
                or_(
                    Invoice.id == params.invoice_id_or_number,
                    Invoice.invoice_number == params.invoice_id_or_number,
                )
            )
            .options(
                joinedload(Invoice.vendor),
                joinedload(Invoice.line_items),
                joinedload(Invoice.payments),
            )
        )
        .unique()
        .scalars()
        .first()
    )
    if not inv:
        raise ResourceNotFoundError("Invoice", params.invoice_id_or_number)

    return GetInvoiceDetailsOutput(
        invoice=_serialize_summary(inv),
        tax_amount=str(Decimal(str(inv.tax_amount)).quantize(Decimal("0.01"))),
        vendor_email=inv.vendor.email if inv.vendor else "",
        line_items=[
            {
                "description": li.description,
                "quantity": str(li.quantity),
                "unit_price": str(li.unit_price),
                "tax_rate": str(li.tax_rate),
                "total": str(li.total),
            }
            for li in inv.line_items
        ],
        payments=[
            {
                "id": p.id,
                "amount": str(p.amount),
                "currency": p.currency,
                "payment_date": p.payment_date.isoformat(),
                "transaction_reference": p.transaction_reference,
                "status": p.status,
            }
            for p in inv.payments
        ],
        notes=inv.notes,
    )


class GetOverdueInvoicesInput(BaseModel):
    min_days_overdue: int = Field(default=1, ge=0)
    vendor_name: str | None = None
    currency: str | None = None


class GetOverdueInvoicesOutput(BaseModel):
    count: int
    total_outstanding_by_currency: dict[str, str]
    invoices: list[InvoiceSummaryItem]


def handle_get_overdue_invoices(
    db: Session, params: GetOverdueInvoicesInput, _ctx: dict[str, Any]
) -> GetOverdueInvoicesOutput:
    stmt = select(Invoice).join(Vendor).options(joinedload(Invoice.vendor), joinedload(Invoice.payments))
    if params.vendor_name:
        stmt = stmt.where(Vendor.name.ilike(f"%{params.vendor_name.strip()}%"))
    if params.currency:
        stmt = stmt.where(Invoice.currency == params.currency.upper())

    all_rows = db.execute(stmt.order_by(Invoice.due_date.asc())).unique().scalars().all()
    today = date.today()
    overdue_items: list[InvoiceSummaryItem] = []
    totals: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))

    for inv in all_rows:
        paid, outstanding, days_overdue = compute_invoice_financials(inv, as_of=today)
        if outstanding > Decimal("0.00") and days_overdue >= params.min_days_overdue:
            overdue_items.append(_serialize_summary(inv, as_of=today))
            totals[inv.currency] += outstanding

    return GetOverdueInvoicesOutput(
        count=len(overdue_items),
        total_outstanding_by_currency={k: str(v.quantize(Decimal("0.01"))) for k, v in sorted(totals.items())},
        invoices=overdue_items,
    )


class CalculateOutstandingBalanceInput(BaseModel):
    vendor_name: str | None = None
    vendor_id: str | None = None
    invoice_number: str | None = None


class CalculateOutstandingBalanceOutput(BaseModel):
    scope: str
    invoice_count: int
    total_invoiced_by_currency: dict[str, str]
    total_paid_by_currency: dict[str, str]
    outstanding_by_currency: dict[str, str]
    overdue_by_currency: dict[str, str]


def handle_calculate_outstanding_balance(
    db: Session, params: CalculateOutstandingBalanceInput, _ctx: dict[str, Any]
) -> CalculateOutstandingBalanceOutput:
    stmt = select(Invoice).join(Vendor).options(joinedload(Invoice.vendor), joinedload(Invoice.payments))
    scope = "All Vendors"
    if params.vendor_id:
        stmt = stmt.where(Invoice.vendor_id == params.vendor_id)
        scope = f"Vendor {params.vendor_id}"
    elif params.vendor_name:
        stmt = stmt.where(Vendor.name.ilike(f"%{params.vendor_name.strip()}%"))
        scope = params.vendor_name.strip()
    if params.invoice_number:
        stmt = stmt.where(Invoice.invoice_number == params.invoice_number)
        scope = f"Invoice {params.invoice_number}"

    invoices = db.execute(stmt).unique().scalars().all()
    invoiced: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    paid_map: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    outstanding_map: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    overdue_map: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    today = date.today()

    for inv in invoices:
        paid, outstanding, days_overdue = compute_invoice_financials(inv, as_of=today)
        invoiced[inv.currency] += Decimal(str(inv.total_amount))
        paid_map[inv.currency] += paid
        outstanding_map[inv.currency] += outstanding
        if days_overdue > 0:
            overdue_map[inv.currency] += outstanding

    fmt = lambda d: {k: str(v.quantize(Decimal("0.01"))) for k, v in sorted(d.items())}
    return CalculateOutstandingBalanceOutput(
        scope=scope,
        invoice_count=len(invoices),
        total_invoiced_by_currency=fmt(invoiced),
        total_paid_by_currency=fmt(paid_map),
        outstanding_by_currency=fmt(outstanding_map),
        overdue_by_currency=fmt(overdue_map),
    )


class DetectDuplicateInvoicesInput(BaseModel):
    vendor_name: str | None = None
    min_confidence: float = Field(default=0.70, ge=0.0, le=1.0)


class DuplicatePair(BaseModel):
    classification: str  # confirmed_duplicate | potential_duplicate
    confidence: float
    reason: str
    primary_invoice: str
    duplicate_invoice: str
    vendor_name: str
    amount: str
    currency: str


class DetectDuplicateInvoicesOutput(BaseModel):
    confirmed_count: int
    potential_count: int
    duplicates: list[DuplicatePair]


def handle_detect_duplicate_invoices(
    db: Session, params: DetectDuplicateInvoicesInput, _ctx: dict[str, Any]
) -> DetectDuplicateInvoicesOutput:
    stmt = select(Invoice).join(Vendor).options(
        joinedload(Invoice.vendor), joinedload(Invoice.line_items)
    )
    if params.vendor_name:
        stmt = stmt.where(Vendor.name.ilike(f"%{params.vendor_name.strip()}%"))

    invoices = db.execute(stmt.order_by(Invoice.invoice_date.asc())).unique().scalars().all()
    duplicates: list[DuplicatePair] = []
    seen_pairs: set[tuple[str, str]] = set()

    for i in range(len(invoices)):
        a = invoices[i]
        desc_a = " ".join(li.description for li in a.line_items)
        for j in range(i + 1, len(invoices)):
            b = invoices[j]
            if a.vendor_id != b.vendor_id or a.currency != b.currency:
                continue
            pair_key = (min(a.id, b.id), max(a.id, b.id))
            if pair_key in seen_pairs:
                continue

            amt_a = Decimal(str(a.total_amount)).quantize(Decimal("0.01"))
            amt_b = Decimal(str(b.total_amount)).quantize(Decimal("0.01"))
            date_diff = abs((a.invoice_date - b.invoice_date).days)
            desc_b = " ".join(li.description for li in b.line_items)
            desc_sim = fuzz.token_set_ratio(desc_a, desc_b) / 100.0 if (desc_a and desc_b) else 0.7

            if a.invoice_number.strip().upper() == b.invoice_number.strip().upper() and amt_a == amt_b:
                seen_pairs.add(pair_key)
                duplicates.append(
                    DuplicatePair(
                        classification="confirmed_duplicate",
                        confidence=0.99,
                        reason="Exact invoice number, vendor, currency, and total amount match.",
                        primary_invoice=f"{a.invoice_number} ({a.id})",
                        duplicate_invoice=f"{b.invoice_number} ({b.id})",
                        vendor_name=a.vendor.name if a.vendor else a.vendor_id,
                        amount=str(amt_a),
                        currency=a.currency,
                    )
                )
            elif amt_a == amt_b and date_diff <= 7:
                num_sim = fuzz.ratio(a.invoice_number.upper(), b.invoice_number.upper()) / 100.0
                confidence = round(min(0.95, 0.50 + 0.30 * num_sim + 0.20 * desc_sim), 2)
                if confidence >= params.min_confidence:
                    seen_pairs.add(pair_key)
                    duplicates.append(
                        DuplicatePair(
                            classification="potential_duplicate",
                            confidence=confidence,
                            reason=(
                                f"Same vendor and amount ({a.currency} {amt_a}) within {date_diff} days; "
                                f"invoice number similarity {num_sim:.0%}, description similarity {desc_sim:.0%}."
                            ),
                            primary_invoice=f"{a.invoice_number} ({a.id})",
                            duplicate_invoice=f"{b.invoice_number} ({b.id})",
                            vendor_name=a.vendor.name if a.vendor else a.vendor_id,
                            amount=str(amt_a),
                            currency=a.currency,
                        )
                    )

    confirmed_count = sum(1 for d in duplicates if d.classification == "confirmed_duplicate")
    potential_count = sum(1 for d in duplicates if d.classification == "potential_duplicate")
    return DetectDuplicateInvoicesOutput(
        confirmed_count=confirmed_count,
        potential_count=potential_count,
        duplicates=duplicates,
    )


def register_invoice_tools() -> None:
    tool_registry.register(
        RegisteredTool(
            name="search_invoices",
            description="Search invoices by invoice number, vendor name, status, or currency.",
            is_write=False,
            input_schema=SearchInvoicesInput,
            output_schema=SearchInvoicesOutput,
            handler=handle_search_invoices,
        )
    )
    tool_registry.register(
        RegisteredTool(
            name="get_invoice_details",
            description="Retrieve complete invoice details including line items and payments.",
            is_write=False,
            input_schema=GetInvoiceDetailsInput,
            output_schema=GetInvoiceDetailsOutput,
            handler=handle_get_invoice_details,
        )
    )
    tool_registry.register(
        RegisteredTool(
            name="get_overdue_invoices",
            description="Find overdue invoices with deterministic days overdue and outstanding totals.",
            is_write=False,
            input_schema=GetOverdueInvoicesInput,
            output_schema=GetOverdueInvoicesOutput,
            handler=handle_get_overdue_invoices,
        )
    )
    tool_registry.register(
        RegisteredTool(
            name="calculate_outstanding_balance",
            description="Deterministically calculate invoiced, paid, outstanding, and overdue balances.",
            is_write=False,
            input_schema=CalculateOutstandingBalanceInput,
            output_schema=CalculateOutstandingBalanceOutput,
            handler=handle_calculate_outstanding_balance,
        )
    )
    tool_registry.register(
        RegisteredTool(
            name="detect_duplicate_invoices",
            description="Detect confirmed and potential duplicate invoices with confidence scoring.",
            is_write=False,
            input_schema=DetectDuplicateInvoicesInput,
            output_schema=DetectDuplicateInvoicesOutput,
            handler=handle_detect_duplicate_invoices,
        )
    )
