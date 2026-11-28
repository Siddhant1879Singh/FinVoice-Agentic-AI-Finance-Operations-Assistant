"""Shared deterministic finance utility functions.

Extracted here to break the circular import:
  tools/invoice_tools.py  ←→  api/routes/invoices.py
Both now import from this module instead of each other.
"""

from datetime import date
from decimal import Decimal

from app.database.models import Invoice


def compute_invoice_financials(
    invoice: Invoice, as_of: date | None = None
) -> tuple[Decimal, Decimal, int]:
    """Deterministically compute (paid_amount, outstanding_amount, days_overdue).

    Args:
        invoice: Invoice ORM object (must have .payments eagerly loaded).
        as_of:   Reference date for days-overdue calculation. Defaults to today.

    Returns:
        (paid, outstanding, days_overdue) — all Decimal-safe, never LLM-computed.
    """
    ref_date = as_of or date.today()
    paid = sum(
        (Decimal(str(p.amount)) for p in invoice.payments if p.status == "completed"),
        Decimal("0.00"),
    ).quantize(Decimal("0.01"))
    total = Decimal(str(invoice.total_amount)).quantize(Decimal("0.01"))
    outstanding = max(Decimal("0.00"), total - paid).quantize(Decimal("0.01"))
    days_overdue = 0
    if outstanding > Decimal("0.00") and invoice.due_date < ref_date:
        days_overdue = (ref_date - invoice.due_date).days
    return paid, outstanding, days_overdue
