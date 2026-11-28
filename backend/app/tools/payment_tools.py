"""Payment history and deterministic financial summary tools."""

from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.routes.invoices import compute_invoice_financials
from app.database.models import Invoice, Payment, Vendor
from app.tools.base import RegisteredTool, tool_registry


class GetPaymentHistoryInput(BaseModel):
    invoice_number: str | None = None
    vendor_name: str | None = None
    limit: int = Field(default=30, ge=1, le=100)


class GetPaymentHistoryOutput(BaseModel):
    count: int
    total_by_currency: dict[str, str]
    payments: list[dict[str, Any]]


def handle_get_payment_history(
    db: Session, params: GetPaymentHistoryInput, _ctx: dict[str, Any]
) -> GetPaymentHistoryOutput:
    stmt = (
        select(Payment)
        .join(Invoice)
        .join(Vendor)
        .options(joinedload(Payment.invoice).joinedload(Invoice.vendor))
    )
    if params.invoice_number:
        stmt = stmt.where(
            or_(
                Invoice.invoice_number == params.invoice_number,
                Invoice.id == params.invoice_number,
            )
        )
    if params.vendor_name:
        stmt = stmt.where(Vendor.name.ilike(f"%{params.vendor_name.strip()}%"))

    rows = db.execute(stmt.order_by(Payment.payment_date.desc()).limit(params.limit)).unique().scalars().all()
    totals: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    serialized = []
    for p in rows:
        amt = Decimal(str(p.amount)).quantize(Decimal("0.01"))
        if p.status == "completed":
            totals[p.currency] += amt
        serialized.append(
            {
                "id": p.id,
                "invoice_number": p.invoice.invoice_number if p.invoice else p.invoice_id,
                "vendor_name": p.invoice.vendor.name if (p.invoice and p.invoice.vendor) else "Unknown",
                "amount": str(amt),
                "currency": p.currency,
                "payment_date": p.payment_date.isoformat(),
                "transaction_reference": p.transaction_reference,
                "provider": p.provider,
                "status": p.status,
            }
        )

    return GetPaymentHistoryOutput(
        count=len(serialized),
        total_by_currency={k: str(v.quantize(Decimal("0.01"))) for k, v in sorted(totals.items())},
        payments=serialized,
    )


class GenerateFinancialSummaryInput(BaseModel):
    month: int | None = Field(default=None, ge=1, le=12)
    year: int | None = Field(default=None, ge=2020, le=2035)
    currency: str | None = None


class GenerateFinancialSummaryOutput(BaseModel):
    period_label: str
    total_invoices: int
    status_breakdown: dict[str, int]
    total_invoiced_by_currency: dict[str, str]
    total_paid_by_currency: dict[str, str]
    total_outstanding_by_currency: dict[str, str]
    total_overdue_by_currency: dict[str, str]
    top_vendors_by_outstanding: list[dict[str, Any]]


def handle_generate_financial_summary(
    db: Session, params: GenerateFinancialSummaryInput, _ctx: dict[str, Any]
) -> GenerateFinancialSummaryOutput:
    stmt = select(Invoice).options(joinedload(Invoice.vendor), joinedload(Invoice.payments))
    if params.currency:
        stmt = stmt.where(Invoice.currency == params.currency.upper())

    invoices = db.execute(stmt).unique().scalars().all()
    today = date.today()
    period_label = "All Time"
    if params.month and params.year:
        invoices = [
            inv for inv in invoices if inv.due_date.month == params.month and inv.due_date.year == params.year
        ]
        period_label = f"{params.year}-{params.month:02d}"
    elif params.month:
        invoices = [inv for inv in invoices if inv.due_date.month == params.month]
        period_label = f"Month {params.month:02d}"

    status_counts: dict[str, int] = defaultdict(int)
    invoiced: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    paid_map: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    outstanding_map: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    overdue_map: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    vendor_exposure: dict[tuple[str, str], Decimal] = defaultdict(lambda: Decimal("0.00"))

    for inv in invoices:
        status_counts[inv.status] += 1
        paid, outstanding, days_overdue = compute_invoice_financials(inv, as_of=today)
        invoiced[inv.currency] += Decimal(str(inv.total_amount))
        paid_map[inv.currency] += paid
        outstanding_map[inv.currency] += outstanding
        if days_overdue > 0:
            overdue_map[inv.currency] += outstanding
        if outstanding > Decimal("0.00"):
            v_name = inv.vendor.name if inv.vendor else inv.vendor_id
            vendor_exposure[(v_name, inv.currency)] += outstanding

    top_vendors = [
        {"vendor_name": k[0], "currency": k[1], "outstanding_amount": str(v.quantize(Decimal("0.01")))}
        for k, v in sorted(vendor_exposure.items(), key=lambda kv: kv[1], reverse=True)[:8]
    ]
    fmt = lambda d: {k: str(v.quantize(Decimal("0.01"))) for k, v in sorted(d.items())}

    return GenerateFinancialSummaryOutput(
        period_label=period_label,
        total_invoices=len(invoices),
        status_breakdown=dict(status_counts),
        total_invoiced_by_currency=fmt(invoiced),
        total_paid_by_currency=fmt(paid_map),
        total_outstanding_by_currency=fmt(outstanding_map),
        total_overdue_by_currency=fmt(overdue_map),
        top_vendors_by_outstanding=top_vendors,
    )


def register_payment_tools() -> None:
    tool_registry.register(
        RegisteredTool(
            name="get_payment_history",
            description="Retrieve historical payment records for an invoice or vendor.",
            is_write=False,
            input_schema=GetPaymentHistoryInput,
            output_schema=GetPaymentHistoryOutput,
            handler=handle_get_payment_history,
        )
    )
    tool_registry.register(
        RegisteredTool(
            name="generate_financial_summary",
            description="Generate deterministic financial overview grouped by currency, status, and vendor.",
            is_write=False,
            input_schema=GenerateFinancialSummaryInput,
            output_schema=GenerateFinancialSummaryOutput,
            handler=handle_generate_financial_summary,
        )
    )
