"""Upload validation, storage, invoice creation, and automatic 3-way reconciliation."""

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import FinVoiceError
from app.database.models import AuditLog, Invoice, InvoiceLineItem, Vendor
from app.ocr.extractor import ExtractedInvoiceSchema, extract_invoice_from_bytes
from app.services.storage import build_object_key, get_storage_provider, sanitize_filename
from app.tools.procurement_tools import run_three_way_reconciliation

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".txt"}


def process_uploaded_invoice(
    db: Session,
    *,
    file_bytes: bytes,
    filename: str,
    user_id: str,
    upload_dir: str | None = None,
) -> dict[str, Any]:
    """Validate upload, run OCR extraction, create invoice if valid, and run 3-way match."""
    settings = get_settings()
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise FinVoiceError(
            f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
            code="INVALID_FILE_TYPE",
            status_code=400,
        )
    if len(file_bytes) == 0:
        raise FinVoiceError("Uploaded file is empty.", code="EMPTY_FILE", status_code=400)
    if len(file_bytes) > settings.max_upload_size_bytes:
        raise FinVoiceError(
            f"File size exceeds maximum limit of {settings.max_upload_size_mb} MB.",
            code="FILE_TOO_LARGE",
            status_code=413,
        )

    content_type_map = {
        ".pdf": "application/pdf",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".txt": "text/plain",
    }
    if upload_dir is not None:
        target_dir = Path(upload_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        safe_name = f"{uuid.uuid4().hex}_{sanitize_filename(filename)}"
        saved_path = target_dir / safe_name
        saved_path.write_bytes(file_bytes)
        storage_ref = str(saved_path)
    else:
        storage = get_storage_provider()
        object_key = build_object_key("uploads", filename)
        storage_ref = storage.save(object_key, file_bytes, content_type=content_type_map.get(ext, "application/octet-stream"))

    extracted: ExtractedInvoiceSchema = extract_invoice_from_bytes(file_bytes, filename)

    if extracted.quality_status == "low_quality" or extracted.missing_fields:
        return {
            "status": "needs_review",
            "saved_path": storage_ref,
            "extracted": extracted.model_dump(mode="json"),
            "invoice_id": None,
            "reconciliation": None,
            "message": (
                f"Document extraction status '{extracted.quality_status}'. "
                f"Missing fields: {', '.join(extracted.missing_fields) or 'low OCR clarity'}."
            ),
        }

    # Resolve vendor
    vendor = db.scalar(
        select(Vendor).where(Vendor.name.ilike(f"%{extracted.vendor_name.strip()}%"))
    )
    if not vendor:
        return {
            "status": "needs_review",
            "saved_path": storage_ref,
            "extracted": extracted.model_dump(mode="json"),
            "invoice_id": None,
            "reconciliation": None,
            "message": f"Vendor '{extracted.vendor_name}' was not found in vendor master.",
        }

    inv_num = extracted.invoice_number or f"INV-UPL-{uuid.uuid4().hex[:6].upper()}"
    inv_date = extracted.invoice_date or date.today()
    due_date = extracted.due_date or (inv_date + timedelta(days=30))
    total_amt = extracted.total_amount or Decimal("0.00")

    invoice = Invoice(
        invoice_number=inv_num,
        vendor_id=vendor.id,
        invoice_date=inv_date,
        due_date=due_date,
        total_amount=total_amt,
        tax_amount=extracted.tax_amount,
        currency=extracted.currency,
        status="pending",
        reconciliation_status="unreconciled",
        po_number=extracted.po_number,
        document_path=storage_ref,
        notes=f"Uploaded via OCR pipeline (confidence {extracted.ocr_confidence:.2f})",
    )
    for li in extracted.line_items:
        invoice.line_items.append(
            InvoiceLineItem(
                description=li.description,
                quantity=li.quantity,
                unit_price=li.unit_price,
                tax_rate=li.tax_rate,
                total=li.total,
            )
        )
    db.add(invoice)
    db.flush()

    recon = run_three_way_reconciliation(db, invoice, persist_record=True)
    db.add(
        AuditLog(
            user_id=user_id,
            action="invoice_uploaded_and_reconciled",
            resource_type="invoice",
            resource_id=invoice.id,
            details={
                "invoice_number": invoice.invoice_number,
                "match_status": recon.match_status,
                "ocr_confidence": extracted.ocr_confidence,
            },
        )
    )
    db.flush()

    return {
        "status": "processed",
        "saved_path": str(saved_path),
        "extracted": extracted.model_dump(mode="json"),
        "invoice_id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "reconciliation": recon.model_dump(mode="json"),
        "message": recon.summary,
    }
