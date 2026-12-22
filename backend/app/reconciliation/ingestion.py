"""Source adapters for CSV uploads and existing FinVoice database records."""

from __future__ import annotations

import csv
import io
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database.models import Invoice, Payment
from app.reconciliation.schemas import SourceType


class CSVSchemaError(ValueError):
    """Raised when an uploaded CSV file fails schema validation."""

    def __init__(self, source: SourceType, message: str, row_errors: list[dict[str, Any]] | None = None):
        super().__init__(message)
        self.source = source
        self.row_errors = row_errors or []


REQUIRED_COLUMNS: dict[SourceType, set[str]] = {
    SourceType.LEDGER: {"ledger_id", "posting_date", "amount", "vendor_account"},
    SourceType.BANK: {"transaction_id", "value_date", "settled_amount", "statement_narrative"},
    SourceType.INVOICE: {"internal_invoice_id", "invoice_date", "total_amount", "supplier_name"},
}


def parse_csv_bytes(source: SourceType, content: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse and validate CSV bytes for a given source type, returning (rows, columns)."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CSVSchemaError(source, f"CSV file for {source.value} must be UTF-8 encoded.") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise CSVSchemaError(source, f"CSV file for {source.value} is empty or missing headers.")

    columns = [c.strip() for c in reader.fieldnames if c]
    missing = REQUIRED_COLUMNS[source] - set(columns)
    if missing:
        raise CSVSchemaError(
            source,
            f"Missing required {source.value} CSV columns: {', '.join(sorted(missing))}. "
            f"Found: {', '.join(columns)}",
        )

    rows: list[dict[str, Any]] = []
    row_errors: list[dict[str, Any]] = []
    for idx, raw_row in enumerate(reader, start=2):
        cleaned = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in raw_row.items() if k}
        if not any(cleaned.values()):
            continue
        for req_col in REQUIRED_COLUMNS[source]:
            if not cleaned.get(req_col):
                row_errors.append({"row": idx, "column": req_col, "error": "Value is required"})
        rows.append(cleaned)

    if row_errors:
        raise CSVSchemaError(
            source,
            f"{source.value} CSV contains {len(row_errors)} validation error(s) (first at row {row_errors[0]['row']}).",
            row_errors=row_errors[:20],
        )

    return rows, columns


def load_database_records_for_reconciliation(db: Session) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Build multi-source reconciliation inputs from existing FinVoice invoices and payments."""
    invoices = (
        db.execute(
            select(Invoice).options(joinedload(Invoice.vendor), joinedload(Invoice.payments))
        )
        .unique()
        .scalars()
        .all()
    )
    payments = (
        db.execute(
            select(Payment).options(joinedload(Payment.invoice).joinedload(Invoice.vendor))
        )
        .unique()
        .scalars()
        .all()
    )

    invoice_rows: list[dict[str, Any]] = []
    ledger_rows: list[dict[str, Any]] = []
    bank_rows: list[dict[str, Any]] = []

    for inv in invoices:
        vendor_name = inv.vendor.name if inv.vendor else inv.vendor_id
        invoice_rows.append({
            "internal_invoice_id": inv.id,
            "invoice_date": inv.invoice_date.isoformat(),
            "total_amount": str(inv.total_amount),
            "billing_currency": inv.currency,
            "supplier_name": vendor_name,
            "invoice_number": inv.invoice_number,
        })
        ledger_rows.append({
            "ledger_id": f"LED-{inv.invoice_number}",
            "posting_date": inv.invoice_date.isoformat(),
            "amount": str(inv.total_amount),
            "currency": inv.currency,
            "vendor_account": vendor_name,
            "reference": inv.invoice_number,
            "entry_type": "DEBIT",
        })

    for p in payments:
        if p.status != "completed":
            continue
        vendor_name = (
            p.invoice.vendor.name
            if p.invoice and p.invoice.vendor
            else (p.invoice.vendor_id if p.invoice else "Unknown Vendor")
        )
        inv_ref = p.invoice.invoice_number if p.invoice else p.transaction_reference
        bank_rows.append({
            "transaction_id": p.transaction_reference or p.id,
            "value_date": p.payment_date.isoformat(),
            "settled_amount": str(p.amount),
            "currency_code": p.currency,
            "statement_narrative": vendor_name,
            "ref_code": inv_ref,
            "direction": "OUT",
        })

    return ledger_rows, bank_rows, invoice_rows
