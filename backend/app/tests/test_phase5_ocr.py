"""Phase 5 tests: PDF/Image OCR extraction, upload validation, and 3-way reconciliation."""

from decimal import Decimal
import io

from PIL import Image, ImageDraw
import pytest
from reportlab.pdfgen import canvas

from app.core.errors import FinVoiceError
from app.ocr.processor import process_uploaded_invoice


def _make_sample_invoice_pdf(
    invoice_number: str,
    vendor_name: str,
    po_number: str,
    total: str,
    tax: str = "0.00",
    currency: str = "INR",
) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 760, f"Vendor: {vendor_name}")
    c.drawString(72, 740, f"Invoice Number: {invoice_number}")
    c.drawString(72, 720, f"PO Number: {po_number}")
    c.drawString(72, 700, "Invoice Date: 2026-11-01")
    c.drawString(72, 680, "Due Date: 2026-12-01")
    c.drawString(72, 650, f"Tax Amount: {currency} {tax}")
    c.drawString(72, 630, f"Total Amount: {currency} {total}")
    c.save()
    return buf.getvalue()


def test_pdf_invoice_upload_and_matched_reconciliation(db_session, tmp_path):
    # PO-2003 belongs to Bharat Logistics Solutions; let's inspect its exact amount in DB
    from sqlalchemy import select
    from app.database.models import PurchaseOrder

    po = db_session.scalar(select(PurchaseOrder).where(PurchaseOrder.po_number == "PO-2003"))
    assert po is not None

    pdf_bytes = _make_sample_invoice_pdf(
        invoice_number="INV-OCR-9001",
        vendor_name="Bharat Logistics Solutions",
        po_number="PO-2003",
        total=str(Decimal(str(po.total_amount)).quantize(Decimal("0.01"))),
        currency=po.currency,
    )
    res = process_uploaded_invoice(
        db_session,
        file_bytes=pdf_bytes,
        filename="bharat_inv.pdf",
        user_id="user-analyst-001",
        upload_dir=str(tmp_path),
    )
    assert res["status"] == "processed"
    assert res["reconciliation"]["match_status"] == "matched"
    assert res["reconciliation"]["approved_for_payment"] is True


def test_pdf_price_mismatch_and_duplicate_never_auto_approved(db_session, tmp_path):
    # Price mismatch against PO-2003
    pdf_mismatch = _make_sample_invoice_pdf(
        invoice_number="INV-OCR-MISMATCH",
        vendor_name="Bharat Logistics Solutions",
        po_number="PO-2003",
        total="999999.00",
        currency="INR",
    )
    res = process_uploaded_invoice(
        db_session,
        file_bytes=pdf_mismatch,
        filename="mismatch.pdf",
        user_id="user-analyst-001",
        upload_dir=str(tmp_path),
    )
    assert res["status"] == "processed"
    assert res["reconciliation"]["match_status"] == "mismatch"
    assert res["reconciliation"]["approved_for_payment"] is False

    # Duplicate invoice number INV-1001 for Acme Technologies
    pdf_dup = _make_sample_invoice_pdf(
        invoice_number="INV-1001",
        vendor_name="Acme Technologies Pvt Ltd",
        po_number="PO-2001",
        total="145000.00",
        currency="INR",
    )
    res_dup = process_uploaded_invoice(
        db_session,
        file_bytes=pdf_dup,
        filename="dup.pdf",
        user_id="user-analyst-001",
        upload_dir=str(tmp_path),
    )
    assert res_dup["reconciliation"]["match_status"] == "flagged_duplicate"
    assert res_dup["reconciliation"]["approved_for_payment"] is False


def test_poor_quality_image_and_invalid_extension(db_session, tmp_path):
    # Blank image -> low_quality / needs_review
    img = Image.new("RGB", (300, 120), color="white")
    draw = ImageDraw.Draw(img)
    draw.point([(10, 10)], fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    res = process_uploaded_invoice(
        db_session,
        file_bytes=buf.getvalue(),
        filename="blank.png",
        user_id="user-analyst-001",
        upload_dir=str(tmp_path),
    )
    assert res["status"] == "needs_review"
    assert res["invoice_id"] is None

    with pytest.raises(FinVoiceError):
        process_uploaded_invoice(
            db_session,
            file_bytes=b"malware",
            filename="evil.exe",
            user_id="user-analyst-001",
            upload_dir=str(tmp_path),
        )
