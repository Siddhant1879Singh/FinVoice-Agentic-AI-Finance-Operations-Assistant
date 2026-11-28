"""Financial domain Pydantic v2 schemas for invoices, vendors, payments, approvals, and analytics."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class PaginatedMeta(BaseModel):
    total: int
    page: int
    page_size: int


class VendorSummary(BaseModel):
    id: str
    name: str
    email: str
    contact_person: str
    tax_identifier: str
    address: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class VendorDetailResponse(VendorSummary):
    outstanding_balance_inr: Decimal = Decimal("0.00")
    outstanding_balance_usd: Decimal = Decimal("0.00")
    overdue_invoice_count: int = 0
    total_invoices: int = 0
    total_paid_inr: Decimal = Decimal("0.00")
    total_paid_usd: Decimal = Decimal("0.00")


class InvoiceLineItemSchema(BaseModel):
    id: str
    description: str
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    total: Decimal

    model_config = {"from_attributes": True}


class PaymentSchema(BaseModel):
    id: str
    invoice_id: str
    amount: Decimal
    currency: str
    payment_date: date
    transaction_reference: str
    provider: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ReconciliationSchema(BaseModel):
    id: str
    invoice_id: str
    purchase_order_id: str | None
    match_status: str
    discrepancies: dict[str, Any]
    summary: str
    created_at: datetime

    model_config = {"from_attributes": True}


class InvoiceListItem(BaseModel):
    id: str
    invoice_number: str
    vendor_id: str
    vendor_name: str
    invoice_date: date
    due_date: date
    total_amount: Decimal
    tax_amount: Decimal
    paid_amount: Decimal
    outstanding_amount: Decimal
    days_overdue: int
    currency: str
    status: str
    reconciliation_status: str
    po_number: str | None = None


class InvoiceDetailResponse(InvoiceListItem):
    document_path: str | None = None
    notes: str | None = None
    line_items: list[InvoiceLineItemSchema] = []
    payments: list[PaymentSchema] = []
    reconciliations: list[ReconciliationSchema] = []


class PaginatedInvoicesResponse(BaseModel):
    items: list[InvoiceListItem]
    meta: PaginatedMeta


class PaginatedVendorsResponse(BaseModel):
    items: list[VendorDetailResponse]
    meta: PaginatedMeta


class PaginatedPaymentsResponse(BaseModel):
    items: list[PaymentSchema]
    meta: PaginatedMeta


class PaymentApprovalRequest(BaseModel):
    amount: Decimal | None = Field(default=None, gt=0)
    note: str | None = Field(default=None, max_length=500)


class ApprovalResponse(BaseModel):
    id: str
    requested_by: str
    requester_name: str | None = None
    operation_type: str
    resource_type: str
    resource_id: str
    payload: dict[str, Any]
    approval_status: str
    approved_by: str | None = None
    approver_name: str | None = None
    resolution_note: str | None = None
    expires_at: datetime
    resolved_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ApprovalDecisionRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)
