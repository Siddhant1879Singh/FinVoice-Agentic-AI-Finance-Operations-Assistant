"""OCR extraction (PyMuPDF + RapidOCR) and Pydantic structured invoice parsing."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import io
from pathlib import Path
import re
from typing import Any

import fitz  # PyMuPDF
from pydantic import BaseModel, Field

from app.agents.llm_provider import get_llm_service
from app.core.logging import get_logger

logger = get_logger(__name__)

_RAPID_OCR_ENGINE = None


def _get_ocr_engine():
    global _RAPID_OCR_ENGINE
    if _RAPID_OCR_ENGINE is None:
        from rapidocr_onnxruntime import RapidOCR

        _RAPID_OCR_ENGINE = RapidOCR()
    return _RAPID_OCR_ENGINE


class ExtractedLineItemSchema(BaseModel):
    description: str = "Extracted Line Item"
    quantity: Decimal = Decimal("1.000")
    unit_price: Decimal = Decimal("0.00")
    tax_rate: Decimal = Decimal("0.0000")
    total: Decimal = Decimal("0.00")


class ExtractedInvoiceSchema(BaseModel):
    invoice_number: str | None = None
    vendor_name: str | None = None
    po_number: str | None = None
    invoice_date: date | None = None
    due_date: date | None = None
    currency: str = "INR"
    tax_amount: Decimal = Decimal("0.00")
    total_amount: Decimal | None = None
    line_items: list[ExtractedLineItemSchema] = Field(default_factory=list)
    ocr_confidence: float = 0.0
    quality_status: str = "good"  # good | low_quality | incomplete
    missing_fields: list[str] = Field(default_factory=list)
    raw_text: str = ""


def _parse_decimal(raw: str | None) -> Decimal | None:
    if not raw:
        return None
    cleaned = re.sub(r"[,₹$\s]", "", raw.strip())
    try:
        return Decimal(cleaned).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def _parse_date(raw: str | None) -> date | None:
    if not raw:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(raw.strip(), fmt).date()
        except ValueError:
            continue
    return None


def extract_text_via_ocr(file_bytes: bytes, filename: str) -> tuple[str, float]:
    """Extract text from PDF (digital text + OCR fallback for scanned pages) or image bytes."""
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        text_parts: list[str] = []
        confidences: list[float] = []
        for page in doc:
            page_text = page.get_text("text").strip()
            if len(page_text) >= 25:
                text_parts.append(page_text)
                confidences.append(0.95)
            else:
                pix = page.get_pixmap(dpi=180)
                img_bytes = pix.tobytes("png")
                ocr_res, _ = _get_ocr_engine()(img_bytes)
                if ocr_res:
                    page_lines = [item[1] for item in ocr_res]
                    page_confs = [float(item[2]) for item in ocr_res]
                    text_parts.append("\n".join(page_lines))
                    confidences.append(sum(page_confs) / len(page_confs))
        doc.close()
        avg_conf = round(sum(confidences) / len(confidences), 3) if confidences else 0.0
        return "\n\n".join(text_parts), avg_conf

    if ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}:
        ocr_res, _ = _get_ocr_engine()(file_bytes)
        if not ocr_res:
            return "", 0.0
        lines = [item[1] for item in ocr_res]
        confs = [float(item[2]) for item in ocr_res]
        return "\n".join(lines), round(sum(confs) / len(confs), 3)

    return file_bytes.decode("utf-8", errors="replace"), 0.90


def parse_invoice_fields(raw_text: str, ocr_confidence: float) -> ExtractedInvoiceSchema:
    """Parse structured invoice fields deterministically with optional LLM enrichment."""
    inv_match = re.search(r"(?:Invoice\s*(?:No|Number|#)?[:\s]+)([A-Z0-9-]+)", raw_text, re.IGNORECASE)
    if not inv_match:
        inv_match = re.search(r"\b(INV-\d+(?:-[A-Z0-9]+)?)\b", raw_text, re.IGNORECASE)

    po_match = re.search(r"(?:PO\s*(?:No|Number|#)?[:\s]+)?\b(PO-\d+)\b", raw_text, re.IGNORECASE)
    vendor_match = re.search(r"(?:Vendor|From|Supplier|Billed By)[:\s]+([^\n]+)", raw_text, re.IGNORECASE)
    inv_date_match = re.search(r"(?:Invoice\s*Date)[:\s]+([0-9A-Za-z/\- ]+)", raw_text, re.IGNORECASE)
    due_date_match = re.search(r"(?:Due\s*Date)[:\s]+([0-9A-Za-z/\- ]+)", raw_text, re.IGNORECASE)
    total_match = re.search(
        r"(?:Grand\s*Total|Total\s*Amount|Amount\s*Due|Total)[:\s]*(INR|USD|₹|\$)?\s*([0-9,]+\.\d{2}|[0-9,]+)",
        raw_text,
        re.IGNORECASE,
    )
    tax_match = re.search(
        r"(?:Tax|GST|VAT)(?:\s*Amount)?[:\s]*(INR|USD|₹|\$)?\s*([0-9,]+\.\d{2}|[0-9,]+)",
        raw_text,
        re.IGNORECASE,
    )

    currency = "USD" if ("USD" in raw_text.upper() or "$" in raw_text) else "INR"
    if total_match and total_match.group(1):
        cur_tok = total_match.group(1).upper()
        currency = "USD" if cur_tok in {"USD", "$"} else "INR"

    total_amount = _parse_decimal(total_match.group(2)) if total_match else None
    tax_amount = (_parse_decimal(tax_match.group(2)) if tax_match else None) or Decimal("0.00")

    # Line item parsing: "<desc> | qty | unit_price | total" or "Qty x Price"
    line_items: list[ExtractedLineItemSchema] = []
    for line in raw_text.splitlines():
        m = re.search(
            r"^([A-Za-z0-9 &()\-/]{4,80})\s+(\d+(?:\.\d+)?)\s+[xX*@]?\s*(?:INR|USD|₹|\$)?\s*([0-9,]+(?:\.\d{2})?)\s+(?:INR|USD|₹|\$)?\s*([0-9,]+(?:\.\d{2})?)$",
            line.strip(),
        )
        if m:
            qty = Decimal(m.group(2))
            unit_p = _parse_decimal(m.group(3)) or Decimal("0.00")
            line_tot = _parse_decimal(m.group(4)) or (qty * unit_p).quantize(Decimal("0.01"))
            line_items.append(
                ExtractedLineItemSchema(
                    description=m.group(1).strip(),
                    quantity=qty,
                    unit_price=unit_p,
                    total=line_tot,
                )
            )

    if not line_items and total_amount is not None:
        subtotal = max(Decimal("0.00"), total_amount - tax_amount)
        line_items.append(
            ExtractedLineItemSchema(
                description="Extracted Invoice Total",
                quantity=Decimal("1.000"),
                unit_price=subtotal,
                total=total_amount,
            )
        )

    extracted = ExtractedInvoiceSchema(
        invoice_number=inv_match.group(1).upper() if inv_match else None,
        vendor_name=vendor_match.group(1).strip() if vendor_match else None,
        po_number=po_match.group(1).upper() if po_match else None,
        invoice_date=_parse_date(inv_date_match.group(1)) if inv_date_match else None,
        due_date=_parse_date(due_date_match.group(1)) if due_date_match else None,
        currency=currency,
        tax_amount=tax_amount,
        total_amount=total_amount,
        line_items=line_items,
        ocr_confidence=ocr_confidence,
        raw_text=raw_text,
    )

    # Optional LLM structured extraction boost if key fields are missing and live LLM is configured
    llm = get_llm_service()
    if llm.active_provider_info()["active_provider"] != "local_fallback" and (
        not extracted.invoice_number or not extracted.total_amount or not extracted.vendor_name
    ):
        llm_res = llm.invoke_structured(
            "Extract invoice fields accurately from OCR text without inventing missing numbers.",
            raw_text[:3500],
            ExtractedInvoiceSchema,
            fallback_obj=extracted,
        )
        if isinstance(llm_res.parsed, ExtractedInvoiceSchema):
            for field in ("invoice_number", "vendor_name", "po_number", "invoice_date", "due_date", "total_amount"):
                if getattr(extracted, field) is None and getattr(llm_res.parsed, field) is not None:
                    setattr(extracted, field, getattr(llm_res.parsed, field))

    missing = []
    if not extracted.invoice_number:
        missing.append("invoice_number")
    if not extracted.vendor_name:
        missing.append("vendor_name")
    if extracted.total_amount is None:
        missing.append("total_amount")
    extracted.missing_fields = missing

    if len(raw_text.strip()) < 20 or ocr_confidence < 0.45:
        extracted.quality_status = "low_quality"
    elif missing:
        extracted.quality_status = "incomplete"
    else:
        extracted.quality_status = "good"

    return extracted


def extract_invoice_from_bytes(file_bytes: bytes, filename: str) -> ExtractedInvoiceSchema:
    raw_text, conf = extract_text_via_ocr(file_bytes, filename)
    return parse_invoice_fields(raw_text, conf)
