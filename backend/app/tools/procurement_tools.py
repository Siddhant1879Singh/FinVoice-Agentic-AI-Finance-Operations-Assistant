"""Purchase order, goods receipt, and deterministic three-way invoice reconciliation tools."""

from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import ResourceNotFoundError
from app.database.models import GoodsReceipt, Invoice, PurchaseOrder, ReconciliationRecord, Vendor
from app.tools.base import RegisteredTool, tool_registry


class SearchPurchaseOrdersInput(BaseModel):
    po_number: str | None = None
    vendor_name: str | None = None
    limit: int = Field(default=25, ge=1, le=100)


class SearchPurchaseOrdersOutput(BaseModel):
    count: int
    purchase_orders: list[dict[str, Any]]


def handle_search_purchase_orders(
    db: Session, params: SearchPurchaseOrdersInput, _ctx: dict[str, Any]
) -> SearchPurchaseOrdersOutput:
    stmt = (
        select(PurchaseOrder)
        .join(Vendor)
        .options(
            joinedload(PurchaseOrder.vendor),
            joinedload(PurchaseOrder.items),
            joinedload(PurchaseOrder.goods_receipts),
        )
    )
    if params.po_number:
        stmt = stmt.where(PurchaseOrder.po_number.ilike(f"%{params.po_number.strip()}%"))
    if params.vendor_name:
        stmt = stmt.where(Vendor.name.ilike(f"%{params.vendor_name.strip()}%"))

    rows = db.execute(stmt.order_by(PurchaseOrder.order_date.desc()).limit(params.limit)).unique().scalars().all()
    return SearchPurchaseOrdersOutput(
        count=len(rows),
        purchase_orders=[
            {
                "id": po.id,
                "po_number": po.po_number,
                "vendor_name": po.vendor.name if po.vendor else po.vendor_id,
                "order_date": po.order_date.isoformat(),
                "total_amount": str(po.total_amount),
                "currency": po.currency,
                "status": po.status,
                "items": [
                    {
                        "description": it.description,
                        "quantity": str(it.quantity),
                        "unit_price": str(it.unit_price),
                        "total": str(it.total),
                    }
                    for it in po.items
                ],
                "goods_receipt_count": len(po.goods_receipts),
            }
            for po in rows
        ],
    )


class GetGoodsReceiptsInput(BaseModel):
    po_number: str


class GetGoodsReceiptsOutput(BaseModel):
    po_number: str
    count: int
    receipts: list[dict[str, Any]]


def handle_get_goods_receipts(
    db: Session, params: GetGoodsReceiptsInput, _ctx: dict[str, Any]
) -> GetGoodsReceiptsOutput:
    po = (
        db.execute(
            select(PurchaseOrder)
            .where(PurchaseOrder.po_number == params.po_number.strip())
            .options(joinedload(PurchaseOrder.goods_receipts))
        )
        .unique()
        .scalar_one_or_none()
    )
    if not po:
        raise ResourceNotFoundError("PurchaseOrder", params.po_number)
    return GetGoodsReceiptsOutput(
        po_number=po.po_number,
        count=len(po.goods_receipts),
        receipts=[
            {
                "id": g.id,
                "receipt_number": g.receipt_number,
                "received_date": g.received_date.isoformat(),
                "received_quantity": str(g.received_quantity) if g.received_quantity is not None else None,
                "status": g.status,
                "notes": g.notes,
            }
            for g in po.goods_receipts
        ],
    )


class ReconcileInvoiceInput(BaseModel):
    invoice_id_or_number: str
    po_number_override: str | None = None
    persist_record: bool = True


class ReconcileInvoiceOutput(BaseModel):
    invoice_number: str
    po_number: str | None
    match_status: str
    approved_for_payment: bool
    discrepancies: list[dict[str, Any]]
    summary: str


def run_three_way_reconciliation(
    db: Session,
    invoice: Invoice,
    *,
    po_number_override: str | None = None,
    persist_record: bool = True,
) -> ReconcileInvoiceOutput:
    """Deterministic 3-way reconciliation comparing Invoice, PO, and Goods Receipt."""
    discrepancies: list[dict[str, Any]] = []
    po_num = po_number_override or invoice.po_number

    # Check exact duplicate invoices in DB
    dup_rows = db.scalars(
        select(Invoice).where(
            Invoice.invoice_number == invoice.invoice_number,
            Invoice.vendor_id == invoice.vendor_id,
            Invoice.id != invoice.id,
        )
    ).all()
    if dup_rows:
        discrepancies.append(
            {
                "type": "duplicate_invoice",
                "severity": "critical",
                "message": f"Duplicate invoice {invoice.invoice_number} already exists ({dup_rows[0].id}).",
            }
        )

    # Check internal header vs line item math
    inv_total = Decimal(str(invoice.total_amount)).quantize(Decimal("0.01"))
    if invoice.line_items:
        lines_sum = sum((Decimal(str(li.total)) for li in invoice.line_items), Decimal("0.00")).quantize(
            Decimal("0.01")
        )
        if abs(inv_total - lines_sum) > Decimal("1.00"):
            discrepancies.append(
                {
                    "type": "line_item_total_mismatch",
                    "severity": "high",
                    "invoice_total": str(inv_total),
                    "line_items_sum": str(lines_sum),
                    "message": f"Header total {inv_total} does not match line items sum {lines_sum}.",
                }
            )

    if not po_num:
        discrepancies.append(
            {
                "type": "missing_po_reference",
                "severity": "high",
                "message": "Invoice does not reference a purchase order.",
            }
        )
        match_status = "missing_po"
        summary = f"Invoice {invoice.invoice_number} has no purchase order reference for 3-way matching."
        if persist_record:
            invoice.reconciliation_status = match_status
            db.add(
                ReconciliationRecord(
                    invoice_id=invoice.id,
                    purchase_order_id=None,
                    match_status=match_status,
                    discrepancies={"items": discrepancies},
                    summary=summary,
                )
            )
            db.flush()
        return ReconcileInvoiceOutput(
            invoice_number=invoice.invoice_number,
            po_number=None,
            match_status=match_status,
            approved_for_payment=False,
            discrepancies=discrepancies,
            summary=summary,
        )

    po = (
        db.execute(
            select(PurchaseOrder)
            .where(PurchaseOrder.po_number == po_num)
            .options(joinedload(PurchaseOrder.items), joinedload(PurchaseOrder.goods_receipts))
        )
        .unique()
        .scalar_one_or_none()
    )
    if not po:
        discrepancies.append(
            {
                "type": "po_not_found",
                "severity": "critical",
                "message": f"Referenced Purchase Order {po_num} does not exist.",
            }
        )
        match_status = "missing_po"
        summary = f"Referenced PO {po_num} was not found for invoice {invoice.invoice_number}."
        if persist_record:
            invoice.reconciliation_status = match_status
            db.add(
                ReconciliationRecord(
                    invoice_id=invoice.id,
                    purchase_order_id=None,
                    match_status=match_status,
                    discrepancies={"items": discrepancies},
                    summary=summary,
                )
            )
            db.flush()
        return ReconcileInvoiceOutput(
            invoice_number=invoice.invoice_number,
            po_number=po_num,
            match_status=match_status,
            approved_for_payment=False,
            discrepancies=discrepancies,
            summary=summary,
        )

    # Compare vendor & currency
    if po.vendor_id != invoice.vendor_id:
        discrepancies.append(
            {
                "type": "vendor_mismatch",
                "severity": "critical",
                "message": f"Invoice vendor ({invoice.vendor_id}) differs from PO vendor ({po.vendor_id}).",
            }
        )
    if po.currency != invoice.currency:
        discrepancies.append(
            {
                "type": "currency_mismatch",
                "severity": "high",
                "message": f"Invoice currency ({invoice.currency}) differs from PO currency ({po.currency}).",
            }
        )

    # Compare pre-tax subtotal vs PO total (or total when tax=0)
    inv_subtotal = (inv_total - Decimal(str(invoice.tax_amount))).quantize(Decimal("0.01"))
    po_total = Decimal(str(po.total_amount)).quantize(Decimal("0.01"))
    if abs(inv_subtotal - po_total) > Decimal("1.00") and abs(inv_total - po_total) > Decimal("1.00"):
        discrepancies.append(
            {
                "type": "price_or_amount_mismatch",
                "severity": "high",
                "invoice_subtotal": str(inv_subtotal),
                "invoice_total": str(inv_total),
                "po_total": str(po_total),
                "message": f"Invoice subtotal {inv_subtotal} (total {inv_total}) differs from PO amount {po_total}.",
            }
        )

    # Check Goods Receipts
    if not po.goods_receipts:
        discrepancies.append(
            {
                "type": "missing_goods_receipt",
                "severity": "high",
                "message": f"No goods receipt recorded for {po.po_number}.",
            }
        )
    else:
        po_qty = sum((Decimal(str(it.quantity)) for it in po.items), Decimal("0.000"))
        grn_qty = sum(
            (Decimal(str(g.received_quantity or 0)) for g in po.goods_receipts),
            Decimal("0.000"),
        )
        inv_qty = sum((Decimal(str(li.quantity)) for li in invoice.line_items), Decimal("0.000"))
        if grn_qty > Decimal("0") and po_qty > Decimal("0") and grn_qty < po_qty:
            if inv_qty >= po_qty or abs(inv_subtotal - po_total) <= Decimal("1.00"):
                discrepancies.append(
                    {
                        "type": "quantity_mismatch",
                        "severity": "high",
                        "po_quantity": str(po_qty),
                        "received_quantity": str(grn_qty),
                        "message": f"Goods receipt received {grn_qty} units vs PO {po_qty} units billed.",
                    }
                )

    if not discrepancies:
        match_status = "matched"
        summary = f"Three-way match succeeded for {invoice.invoice_number} against {po.po_number} and GRN."
    elif any(d["type"] == "duplicate_invoice" for d in discrepancies):
        match_status = "flagged_duplicate"
        summary = f"Invoice {invoice.invoice_number} flagged as duplicate."
    elif any(d["type"] == "missing_goods_receipt" for d in discrepancies):
        match_status = "missing_grn"
        summary = f"Invoice {invoice.invoice_number} cannot be matched: missing Goods Receipt for {po.po_number}."
    elif any(d["type"] == "quantity_mismatch" for d in discrepancies):
        match_status = "quantity_mismatch"
        summary = f"Quantity discrepancy detected between {invoice.invoice_number}, {po.po_number}, and GRN."
    else:
        match_status = "mismatch"
        summary = f"Reconciliation failed with {len(discrepancies)} discrepancy item(s)."

    if persist_record:
        invoice.reconciliation_status = match_status
        db.add(
            ReconciliationRecord(
                invoice_id=invoice.id,
                purchase_order_id=po.id,
                match_status=match_status,
                discrepancies={"items": discrepancies},
                summary=summary,
            )
        )
        db.flush()

    return ReconcileInvoiceOutput(
        invoice_number=invoice.invoice_number,
        po_number=po.po_number,
        match_status=match_status,
        approved_for_payment=(match_status == "matched"),
        discrepancies=discrepancies,
        summary=summary,
    )


def handle_reconcile_invoice(
    db: Session, params: ReconcileInvoiceInput, _ctx: dict[str, Any]
) -> ReconcileInvoiceOutput:
    inv = (
        db.execute(
            select(Invoice)
            .where(
                or_(
                    Invoice.id == params.invoice_id_or_number,
                    Invoice.invoice_number == params.invoice_id_or_number,
                )
            )
            .options(joinedload(Invoice.line_items), joinedload(Invoice.vendor))
        )
        .unique()
        .scalars()
        .first()
    )
    if not inv:
        raise ResourceNotFoundError("Invoice", params.invoice_id_or_number)
    return run_three_way_reconciliation(
        db,
        inv,
        po_number_override=params.po_number_override,
        persist_record=params.persist_record,
    )


def register_procurement_tools() -> None:
    tool_registry.register(
        RegisteredTool(
            name="search_purchase_orders",
            description="Search purchase orders by PO number or vendor name.",
            is_write=False,
            input_schema=SearchPurchaseOrdersInput,
            output_schema=SearchPurchaseOrdersOutput,
            handler=handle_search_purchase_orders,
        )
    )
    tool_registry.register(
        RegisteredTool(
            name="get_goods_receipts",
            description="Retrieve goods receipt records for a purchase order.",
            is_write=False,
            input_schema=GetGoodsReceiptsInput,
            output_schema=GetGoodsReceiptsOutput,
            handler=handle_get_goods_receipts,
        )
    )
    tool_registry.register(
        RegisteredTool(
            name="reconcile_invoice",
            description="Perform deterministic three-way matching of an invoice against PO and GRN.",
            is_write=False,
            input_schema=ReconcileInvoiceInput,
            output_schema=ReconcileInvoiceOutput,
            handler=handle_reconcile_invoice,
        )
    )
