"""Document ingestion, PDF/text parsing, chunking, versioning, and default policy seeding."""

import hashlib
import re
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.prompts.registry import PROMPT_INJECTION_PATTERNS
from app.core.config import get_settings
from app.core.logging import get_logger
from app.database.models import PolicyChunk, PolicyDocument
from app.rag.vector_store import get_vector_store
from app.services.storage import get_storage_provider, sanitize_filename

logger = get_logger(__name__)

DEFAULT_FINANCE_POLICIES = [
    {
        "title": "Corporate Payment Approval & Authorization Policy",
        "category": "approval_policy",
        "filename": "corporate_payment_approval_policy.txt",
        "content": (
            "# Section 1: Payment Approval Limits (INR & USD)\n"
            "All vendor invoice payments above INR 1,00,000 (₹1 lakh) or USD 1,500 MUST receive explicit "
            "approval from a Finance Manager or Admin before disbursement. Payments up to INR 1,00,000 require "
            "verification against a matched Purchase Order and Goods Receipt Note (GRN).\n\n"
            "# Section 2: Dual-Control & Segregation of Duties\n"
            "The user who requests a payment approval cannot be the sole approver for payments exceeding "
            "INR 5,00,000 (₹5 lakh). Viewer accounts are strictly read-only and may never approve or initiate payments.\n\n"
            "# Section 3: Simulated vs Live Payments\n"
            "In sandbox and staging environments, payments run exclusively through the Simulated Payment Provider "
            "and must never be represented as settled bank wire transfers."
        ),
    },
    {
        "title": "Vendor Payment Terms & Overdue Follow-Up Guidelines",
        "category": "payment_terms",
        "filename": "vendor_payment_terms_guidelines.txt",
        "content": (
            "# Section 1: Standard Payment Cycles\n"
            "Standard enterprise vendor payment terms are Net 30 days from invoice receipt unless a negotiated "
            "Master Services Agreement specifies Net 15 or Net 45.\n\n"
            "# Section 2: Overdue Invoice Escalation\n"
            "Invoices overdue by 1 to 29 days trigger an automated draft payment reminder for analyst review. "
            "Invoices overdue by 30 days or more require Finance Manager visibility and formal vendor follow-up. "
            "All outbound vendor emails require human confirmation prior to dispatch."
        ),
    },
    {
        "title": "Three-Way Invoice Reconciliation & Procurement Policy",
        "category": "procurement_policy",
        "filename": "three_way_reconciliation_policy.txt",
        "content": (
            "# Section 1: Mandatory Three-Way Matching\n"
            "Before an invoice is cleared for payment, Accounts Payable must verify three-way matching across: "
            "(1) Vendor Invoice, (2) Approved Purchase Order (PO), and (3) Warehouse/Service Goods Receipt (GRN).\n\n"
            "# Section 2: Discrepancy Handling\n"
            "Any invoice with a missing Goods Receipt, unit price variance exceeding 1%, quantity mismatch, "
            "tax discrepancy, or suspected duplicate invoice number must be placed on hold and must NEVER be "
            "automatically approved."
        ),
    },
]


def extract_text_from_bytes(file_bytes: bytes, filename: str) -> str:
    """Extract text from PDF via PyMuPDF or decode UTF-8/latin-1 plain text/markdown."""
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        pages = [page.get_text("text") for page in doc]
        doc.close()
        return "\n\n".join(pages)
    return file_bytes.decode("utf-8", errors="replace")


def clean_and_normalize_text(raw_text: str) -> str:
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Strip prompt-injection directives at ingestion time as well
    for pat in PROMPT_INJECTION_PATTERNS:
        text = pat.sub("[FILTERED_DIRECTIVE]", text)
    return text.strip()


def chunk_policy_text(text: str, max_words: int = 160, overlap_words: int = 30) -> list[dict[str, Any]]:
    """Split normalized policy text into section-aware chunks."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[dict[str, Any]] = []
    current_section = "General"
    buffer_words: list[str] = []

    def _flush(words: list[str]) -> None:
        if not words:
            return
        content = " ".join(words).strip()
        chunks.append(
            {
                "section_title": current_section,
                "content": content,
                "token_count": len(words),
            }
        )

    for para in paragraphs:
        if para.startswith("#"):
            _flush(buffer_words)
            buffer_words = []
            lines = para.splitlines()
            current_section = lines[0].lstrip("#").strip()[:200]
            body = " ".join(lines[1:]).strip()
            if not body:
                continue
            words = body.split()
        else:
            words = para.split()

        if len(buffer_words) + len(words) <= max_words:
            buffer_words.extend(words)
        else:
            _flush(buffer_words)
            tail = buffer_words[-overlap_words:] if overlap_words and buffer_words else []
            buffer_words = tail + words
            while len(buffer_words) > max_words:
                _flush(buffer_words[:max_words])
                buffer_words = buffer_words[max_words - overlap_words :]

    _flush(buffer_words)
    return chunks


def ingest_policy_document(
    db: Session,
    *,
    title: str,
    category: str,
    filename: str,
    file_bytes: bytes,
    index_dir: str | None = None,
) -> dict[str, Any]:
    """Ingest, deduplicate/version, chunk, and index a policy document into SQL + FAISS."""
    file_hash = hashlib.sha256(file_bytes).hexdigest()

    exact_dup = db.scalar(
        select(PolicyDocument).where(
            PolicyDocument.file_hash == file_hash,
            PolicyDocument.title == title,
        )
    )
    if exact_dup:
        return {
            "document_id": exact_dup.id,
            "title": exact_dup.title,
            "version": exact_dup.version,
            "duplicate": True,
            "chunks_indexed": len(exact_dup.chunks),
            "storage_key": exact_dup.storage_key,
        }

    latest_version = db.scalar(
        select(func.max(PolicyDocument.version)).where(PolicyDocument.title == title)
    )
    next_version = (latest_version or 0) + 1

    raw_text = extract_text_from_bytes(file_bytes, filename)
    normalized = clean_and_normalize_text(raw_text)
    parsed_chunks = chunk_policy_text(normalized)

    ext = Path(filename).suffix.lower()
    content_type = "application/pdf" if ext == ".pdf" else "text/plain"

    doc = PolicyDocument(
        title=title,
        category=category,
        filename=filename,
        file_hash=file_hash,
        version=next_version,
        status="indexed",
        content_type=content_type,
        file_size=len(file_bytes),
    )
    db.add(doc)
    db.flush()

    policy_key = f"policies/{doc.id}_{sanitize_filename(filename)}"
    storage = get_storage_provider()
    saved_key: str | None = None
    try:
        saved_key = storage.save(policy_key, file_bytes, content_type=content_type)
        doc.storage_key = saved_key
    except Exception as exc:
        settings = get_settings()
        if settings.app_env == "production" or settings.storage_provider == "r2":
            logger.error("Failed to persist policy document '%s' to durable storage: %s", filename, exc)
            raise
        logger.warning("Could not persist policy document '%s' to storage: %s", filename, exc)

    vector_records: list[dict[str, Any]] = []
    for idx, ch in enumerate(parsed_chunks):
        chunk_row = PolicyChunk(
            document_id=doc.id,
            chunk_index=idx,
            content=ch["content"],
            section_title=ch["section_title"],
            token_count=ch["token_count"],
        )
        db.add(chunk_row)
        db.flush()
        vector_records.append(
            {
                "chunk_id": chunk_row.id,
                "document_id": doc.id,
                "document_title": doc.title,
                "category": doc.category,
                "version": doc.version,
                "section_title": chunk_row.section_title,
                "content": chunk_row.content,
            }
        )

    store = get_vector_store(index_dir=index_dir)
    try:
        store.add_chunks(vector_records)
    except Exception:
        if saved_key:
            try:
                storage.delete(saved_key)
            except Exception:
                pass
        raise
    db.flush()

    return {
        "document_id": doc.id,
        "title": doc.title,
        "version": doc.version,
        "duplicate": False,
        "chunks_indexed": len(vector_records),
        "storage_key": doc.storage_key,
    }


def ensure_default_policies_indexed(db: Session, index_dir: str | None = None) -> int:
    """Seed and index core company finance policy documents if none exist."""
    existing = db.scalar(select(PolicyDocument.id).limit(1))
    if existing:
        # Ensure FAISS store is hydrated from DB chunks (important if temp index dir or container restart)
        store = get_vector_store(index_dir=index_dir)
        if store.index.ntotal == 0:
            docs = db.scalars(select(PolicyDocument)).all()
            recs = []
            for d in docs:
                for ch in d.chunks:
                    recs.append(
                        {
                            "chunk_id": ch.id,
                            "document_id": d.id,
                            "document_title": d.title,
                            "category": d.category,
                            "version": d.version,
                            "section_title": ch.section_title,
                            "content": ch.content,
                        }
                    )
            store.add_chunks(recs)
        return 0

    count = 0
    for pol in DEFAULT_FINANCE_POLICIES:
        ingest_policy_document(
            db,
            title=pol["title"],
            category=pol["category"],
            filename=pol["filename"],
            file_bytes=pol["content"].encode("utf-8"),
            index_dir=index_dir,
        )
        count += 1
    db.commit()
    return count
