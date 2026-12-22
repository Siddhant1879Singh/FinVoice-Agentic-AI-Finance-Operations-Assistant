"""FastAPI routes for FinVoice 2.0 Multi-Source Reconciliation, Canonical Explorer, Exceptions & Analytics."""

from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import ResourceNotFoundError
from app.core.security import UserRole, get_current_user, require_roles
from app.database.models import (
    CanonicalTransaction,
    MultiSourceReconciliationRun,
    ReconciliationAIVerification,
    ReconciliationAuditEvent,
    ReconciliationDecision,
    ReconciliationEvalRun,
    ReconciliationException,
    ReconciliationSourceRecord,
    User,
)
from app.database.session import get_db
from app.reconciliation.ingestion import CSVSchemaError, parse_csv_bytes
from app.reconciliation.schemas import ReviewStatus, SourceType
from app.reconciliation.service import (
    execute_and_persist_reconciliation,
    resolve_exception_item,
    run_database_reconciliation,
    run_synthetic_reconciliation_evaluation,
    serialize_run_summary,
)

router = APIRouter(prefix="/api/reconciliation", tags=["Multi-Source Reconciliation"])


class RunDatabaseReconciliationRequest(BaseModel):
    name: str = "Live Ledger-Bank-Invoice Reconciliation"
    ai_provider: str | None = None


class RunSyntheticEvalRequest(BaseModel):
    name: str = "Synthetic Reconciliation Benchmark"
    seed: int = Field(default=42, ge=1, le=999999)
    num_transactions: int = Field(default=40, ge=5, le=500)


class ResolveExceptionRequest(BaseModel):
    review_status: ReviewStatus
    reviewer_note: str = Field(min_length=3, max_length=2000)


@router.post("/validate-csv")
async def validate_csv_upload(
    source: SourceType = Form(...),
    file: UploadFile = File(...),
    _current_user: User = Depends(get_current_user),
):
    """Preview and validate a CSV file schema before running reconciliation."""
    content = await file.read()
    try:
        rows, columns = parse_csv_bytes(source, content)
    except CSVSchemaError as exc:
        raise HTTPException(
            status_code=422,
            detail={"message": str(exc), "source": exc.source.value, "row_errors": exc.row_errors},
        ) from exc

    return {
        "valid": True,
        "source": source.value,
        "filename": file.filename,
        "row_count": len(rows),
        "columns": columns,
        "preview": rows[:5],
    }


@router.post("/run-csv")
async def run_csv_reconciliation(
    name: str = Form(default="CSV Multi-Source Reconciliation"),
    ledger_file: UploadFile | None = File(default=None),
    bank_file: UploadFile | None = File(default=None),
    invoice_file: UploadFile | None = File(default=None),
    idempotent: bool = Form(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.FINANCE_MANAGER, UserRole.FINANCE_ANALYST)
    ),
):
    """Upload up to three CSV sources (Ledger, Bank, Invoice) and run multi-source reconciliation."""
    if not any([ledger_file, bank_file, invoice_file]):
        raise HTTPException(status_code=422, detail="At least one CSV file (ledger, bank, or invoice) is required.")

    ledger_rows: list[dict[str, Any]] = []
    bank_rows: list[dict[str, Any]] = []
    invoice_rows: list[dict[str, Any]] = []

    try:
        if ledger_file:
            ledger_rows, _ = parse_csv_bytes(SourceType.LEDGER, await ledger_file.read())
        if bank_file:
            bank_rows, _ = parse_csv_bytes(SourceType.BANK, await bank_file.read())
        if invoice_file:
            invoice_rows, _ = parse_csv_bytes(SourceType.INVOICE, await invoice_file.read())
    except CSVSchemaError as exc:
        raise HTTPException(
            status_code=422,
            detail={"message": str(exc), "source": exc.source.value, "row_errors": exc.row_errors},
        ) from exc

    result = execute_and_persist_reconciliation(
        db,
        name=name,
        source_mode="csv",
        ledger_raw=ledger_rows,
        bank_raw=bank_rows,
        invoice_raw=invoice_rows,
        user_id=current_user.id,
        idempotent=idempotent,
    )
    db.commit()
    return result


@router.post("/run-database")
def trigger_database_reconciliation(
    body: RunDatabaseReconciliationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.FINANCE_MANAGER, UserRole.FINANCE_ANALYST)
    ),
):
    """Run multi-source reconciliation against existing FinVoice database records."""
    overrides = {"ai_verification": {"provider": body.ai_provider}} if body.ai_provider else None
    result = run_database_reconciliation(
        db,
        name=body.name,
        user_id=current_user.id,
        config_overrides=overrides,
    )
    db.commit()
    return result


@router.post("/evaluate")
def trigger_synthetic_evaluation(
    body: RunSyntheticEvalRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.FINANCE_MANAGER, UserRole.FINANCE_ANALYST)
    ),
):
    """Run reproducible seed-based synthetic ground-truth benchmark evaluation."""
    res = run_synthetic_reconciliation_evaluation(
        db,
        name=body.name,
        seed=body.seed,
        num_transactions=body.num_transactions,
        user_id=current_user.id,
    )
    db.commit()
    return res


@router.get("/runs")
def list_reconciliation_runs(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    runs = db.scalars(
        select(MultiSourceReconciliationRun).order_by(MultiSourceReconciliationRun.created_at.desc()).limit(limit)
    ).all()
    return {"count": len(runs), "runs": [serialize_run_summary(r) for r in runs]}


@router.get("/runs/{run_id}")
def get_reconciliation_run_detail(
    run_id: str,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    run = db.get(MultiSourceReconciliationRun, run_id)
    if not run:
        raise ResourceNotFoundError("ReconciliationRun", run_id)

    canon = db.scalars(
        select(CanonicalTransaction).where(CanonicalTransaction.run_id == run_id).order_by(CanonicalTransaction.canonical_key)
    ).all()
    superseded = db.scalars(
        select(ReconciliationDecision).where(
            ReconciliationDecision.run_id == run_id,
            ReconciliationDecision.status == "SUPERSEDED",
        )
    ).all()
    exceptions = db.scalars(
        select(ReconciliationException).where(ReconciliationException.run_id == run_id)
    ).all()
    ai_verifications = db.scalars(
        select(ReconciliationAIVerification).where(ReconciliationAIVerification.run_id == run_id)
    ).all()
    audit_events = db.scalars(
        select(ReconciliationAuditEvent).where(ReconciliationAuditEvent.run_id == run_id).limit(200)
    ).all()

    return {
        "run": serialize_run_summary(run),
        "canonical_transactions": [
            {
                "id": c.id,
                "canonical_key": c.canonical_key,
                "counterparty": c.counterparty,
                "canonical_entity": c.canonical_entity,
                "transaction_date": c.transaction_date.isoformat(),
                "canonical_amount": str(c.canonical_amount),
                "currency": c.currency,
                "reconciliation_status": c.reconciliation_status,
                "match_stage": c.match_stage,
                "confidence": c.confidence,
                "validation_passed": c.validation_passed,
                "is_duplicate": c.is_duplicate,
                "exception_reason": c.exception_reason,
                "ledger_record_ids": c.ledger_record_ids,
                "bank_record_ids": c.bank_record_ids,
                "invoice_record_ids": c.invoice_record_ids,
                "source_record_keys": c.source_record_keys,
            }
            for c in canon
        ],
        "superseded_proposals": [
            {
                "id": s.id,
                "record_key": s.record_key,
                "stage_resolved": s.stage_resolved,
                "matched_with_ids": s.matched_with_ids,
                "confidence": s.confidence,
                "rationale": s.rationale,
                "metadata": s.metadata_json,
            }
            for s in superseded
        ],
        "exceptions": [_serialize_exception(e) for e in exceptions],
        "ai_verifications": [
            {
                "id": a.id,
                "pair_key": a.pair_key,
                "record_a_key": a.record_a_key,
                "record_b_key": a.record_b_key,
                "decision": a.decision,
                "confidence": a.confidence,
                "rationale": a.rationale,
                "evidence": a.evidence,
                "risk_flags": a.risk_flags,
                "provider_mode": a.provider_mode,
                "model_used": a.model_used,
                "latency_ms": a.latency_ms,
                "cost_usd": a.cost_usd,
            }
            for a in ai_verifications
        ],
        "audit_events": [
            {
                "id": ev.id,
                "record_id": ev.record_id,
                "stage": ev.stage,
                "event": ev.event,
                "decision": ev.decision,
                "score": ev.score,
                "rationale": ev.rationale,
                "metadata": ev.metadata_json,
                "created_at": ev.created_at,
            }
            for ev in audit_events
        ],
    }


@router.get("/runs/{run_id}/report")
def download_reconciliation_report(
    run_id: str,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    """Download CSV report of canonical transactions and match outcomes for a run."""
    run = db.get(MultiSourceReconciliationRun, run_id)
    if not run:
        raise ResourceNotFoundError("ReconciliationRun", run_id)
    canon = db.scalars(
        select(CanonicalTransaction).where(CanonicalTransaction.run_id == run_id).order_by(CanonicalTransaction.canonical_key)
    ).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "canonical_key", "counterparty", "canonical_entity", "transaction_date",
        "canonical_amount", "currency", "reconciliation_status", "match_stage",
        "confidence", "validation_passed", "is_duplicate", "exception_reason",
        "ledger_record_ids", "bank_record_ids", "invoice_record_ids",
    ])
    for c in canon:
        writer.writerow([
            c.canonical_key, c.counterparty, c.canonical_entity or "",
            c.transaction_date.isoformat(), str(c.canonical_amount), c.currency,
            c.reconciliation_status, c.match_stage, c.confidence,
            c.validation_passed, c.is_duplicate, c.exception_reason or "",
            ";".join(c.ledger_record_ids), ";".join(c.bank_record_ids), ";".join(c.invoice_record_ids),
        ])

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=finvoice_reconciliation_{run_id[:8]}.csv"},
    )


@router.get("/transactions")
def list_canonical_transactions(
    run_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    """Explore canonical business transactions with source record linkages."""
    target_run_id = run_id
    if not target_run_id:
        latest = db.scalar(
            select(MultiSourceReconciliationRun.id).order_by(MultiSourceReconciliationRun.created_at.desc()).limit(1)
        )
        target_run_id = latest

    if not target_run_id:
        return {"items": [], "meta": {"total": 0, "page": page, "page_size": page_size}, "run_id": None}

    stmt = select(CanonicalTransaction).where(CanonicalTransaction.run_id == target_run_id)
    if status:
        stmt = stmt.where(CanonicalTransaction.reconciliation_status == status.upper())
    if search:
        pat = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                CanonicalTransaction.canonical_key.ilike(pat),
                CanonicalTransaction.counterparty.ilike(pat),
                CanonicalTransaction.canonical_entity.ilike(pat),
            )
        )

    rows = db.scalars(stmt.order_by(CanonicalTransaction.transaction_date.desc())).all()
    total = len(rows)
    start = (page - 1) * page_size
    paged = rows[start : start + page_size]

    return {
        "run_id": target_run_id,
        "items": [
            {
                "id": c.id,
                "run_id": c.run_id,
                "canonical_key": c.canonical_key,
                "counterparty": c.counterparty,
                "canonical_entity": c.canonical_entity,
                "transaction_date": c.transaction_date.isoformat(),
                "canonical_amount": str(c.canonical_amount),
                "currency": c.currency,
                "reconciliation_status": c.reconciliation_status,
                "match_stage": c.match_stage,
                "confidence": c.confidence,
                "validation_passed": c.validation_passed,
                "is_duplicate": c.is_duplicate,
                "exception_reason": c.exception_reason,
                "ledger_record_ids": c.ledger_record_ids,
                "bank_record_ids": c.bank_record_ids,
                "invoice_record_ids": c.invoice_record_ids,
                "source_record_keys": c.source_record_keys,
            }
            for c in paged
        ],
        "meta": {"total": total, "page": page, "page_size": page_size},
    }


@router.get("/transactions/{tx_id}")
def get_canonical_transaction_detail(
    tx_id: str,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    tx = db.scalar(
        select(CanonicalTransaction).where(
            or_(CanonicalTransaction.id == tx_id, CanonicalTransaction.canonical_key == tx_id)
        )
    )
    if not tx:
        raise ResourceNotFoundError("CanonicalTransaction", tx_id)

    src_records = db.scalars(
        select(ReconciliationSourceRecord).where(
            ReconciliationSourceRecord.run_id == tx.run_id,
            ReconciliationSourceRecord.summary_key.in_(tx.source_record_keys or [""]),
        )
    ).all()
    decisions = db.scalars(
        select(ReconciliationDecision).where(
            ReconciliationDecision.run_id == tx.run_id,
            ReconciliationDecision.record_key.in_(tx.source_record_keys or [""]),
        )
    ).all()
    audit_events = db.scalars(
        select(ReconciliationAuditEvent).where(
            ReconciliationAuditEvent.run_id == tx.run_id,
            ReconciliationAuditEvent.record_id.in_(tx.source_record_keys or [""]),
        )
    ).all()

    return {
        "transaction": {
            "id": tx.id,
            "run_id": tx.run_id,
            "canonical_key": tx.canonical_key,
            "counterparty": tx.counterparty,
            "canonical_entity": tx.canonical_entity,
            "transaction_date": tx.transaction_date.isoformat(),
            "canonical_amount": str(tx.canonical_amount),
            "currency": tx.currency,
            "reconciliation_status": tx.reconciliation_status,
            "match_stage": tx.match_stage,
            "confidence": tx.confidence,
            "validation_passed": tx.validation_passed,
            "is_duplicate": tx.is_duplicate,
            "exception_reason": tx.exception_reason,
            "ledger_record_ids": tx.ledger_record_ids,
            "bank_record_ids": tx.bank_record_ids,
            "invoice_record_ids": tx.invoice_record_ids,
            "source_record_keys": tx.source_record_keys,
        },
        "source_records": [
            {
                "id": s.id,
                "source_type": s.source_type,
                "external_id": s.external_id,
                "summary_key": s.summary_key,
                "record_date": s.record_date.isoformat(),
                "amount": str(s.amount),
                "currency": s.currency,
                "counterparty": s.counterparty,
                "canonical_entity": s.canonical_entity,
                "reference_id": s.reference_id,
                "normalization_notes": s.normalization_notes,
            }
            for s in src_records
        ],
        "decisions": [
            {
                "id": d.id,
                "record_key": d.record_key,
                "status": d.status,
                "stage_resolved": d.stage_resolved,
                "matched_with_ids": d.matched_with_ids,
                "confidence": d.confidence,
                "rationale": d.rationale,
                "validation_result": d.validation_result,
                "raw_scores": d.raw_scores,
            }
            for d in decisions
        ],
        "audit_events": [
            {
                "id": ev.id,
                "record_id": ev.record_id,
                "stage": ev.stage,
                "event": ev.event,
                "decision": ev.decision,
                "score": ev.score,
                "rationale": ev.rationale,
                "created_at": ev.created_at,
            }
            for ev in audit_events
        ],
    }


@router.get("/exceptions")
def list_exceptions(
    run_id: str | None = Query(default=None),
    reason_code: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    source_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    stmt = select(ReconciliationException)
    if run_id:
        stmt = stmt.where(ReconciliationException.run_id == run_id)
    if reason_code:
        stmt = stmt.where(ReconciliationException.reason_code == reason_code.upper())
    if severity:
        stmt = stmt.where(ReconciliationException.severity == severity.lower())
    if review_status:
        stmt = stmt.where(ReconciliationException.review_status == review_status.upper())
    if source_type:
        stmt = stmt.where(ReconciliationException.source_type == source_type.upper())

    rows = db.scalars(stmt.order_by(ReconciliationException.created_at.desc())).all()
    total = len(rows)
    start = (page - 1) * page_size
    return {
        "items": [_serialize_exception(e) for e in rows[start : start + page_size]],
        "meta": {"total": total, "page": page, "page_size": page_size},
    }


@router.post("/exceptions/{exception_id}/resolve")
def resolve_exception_endpoint(
    exception_id: str,
    body: ResolveExceptionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.FINANCE_MANAGER, UserRole.FINANCE_ANALYST)
    ),
):
    """Controlled exception review workflow recording reviewer rationale and audit trail."""
    try:
        exc = resolve_exception_item(
            db,
            exception_id=exception_id,
            review_status=body.review_status,
            reviewer_id=current_user.id,
            reviewer_note=body.reviewer_note,
        )
    except ValueError as exc_err:
        raise ResourceNotFoundError("ReconciliationException", exception_id) from exc_err
    db.commit()
    db.refresh(exc)
    return _serialize_exception(exc)


@router.get("/analytics")
def get_reconciliation_analytics(
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    """Return both live operational reconciliation metrics and offline ground-truth evaluation runs."""
    runs = db.scalars(
        select(MultiSourceReconciliationRun).order_by(MultiSourceReconciliationRun.created_at.desc()).limit(20)
    ).all()
    eval_runs = db.scalars(
        select(ReconciliationEvalRun).order_by(ReconciliationEvalRun.created_at.desc()).limit(20)
    ).all()

    latest_run = runs[0] if runs else None
    latest_eval = eval_runs[0] if eval_runs else None

    return {
        "live_operational": {
            "total_runs": len(runs),
            "latest_run": serialize_run_summary(latest_run) if latest_run else None,
            "run_history": [
                {
                    "id": r.id,
                    "name": r.name,
                    "source_mode": r.source_mode,
                    "total_records": r.total_records,
                    "exact_matches": r.exact_matches,
                    "fuzzy_matches": r.fuzzy_matches,
                    "ai_matches": r.ai_matches,
                    "exceptions_count": r.exceptions_count,
                    "superseded_count": r.superseded_count,
                    "total_canonical_value": float(r.total_canonical_value),
                    "matched_canonical_value": float(r.matched_canonical_value),
                    "unresolved_canonical_value": float(r.unresolved_canonical_value),
                    "processing_time_ms": r.processing_time_ms,
                    "ai_estimated_cost_usd": r.ai_estimated_cost_usd,
                    "created_at": r.created_at,
                }
                for r in reversed(runs)
            ],
        },
        "offline_evaluation": {
            "total_eval_runs": len(eval_runs),
            "latest_benchmark": {
                "id": latest_eval.id,
                "name": latest_eval.name,
                "seed": latest_eval.seed,
                "num_transactions": latest_eval.num_transactions,
                "is_synthetic": latest_eval.is_synthetic,
                "metrics": latest_eval.metrics_json,
                "created_at": latest_eval.created_at,
            }
            if latest_eval
            else None,
            "history": [
                {
                    "id": er.id,
                    "name": er.name,
                    "seed": er.seed,
                    "is_synthetic": er.is_synthetic,
                    "precision": er.precision,
                    "recall": er.recall,
                    "f1_score": er.f1_score,
                    "candidate_recall": er.candidate_recall,
                    "exact_match_coverage": er.exact_match_coverage,
                    "duplicate_escape_rate": er.duplicate_escape_rate,
                    "critical_error_rate": er.critical_error_rate,
                    "silent_drop_count": er.silent_drop_count,
                    "created_at": er.created_at,
                }
                for er in eval_runs
            ],
        },
    }


def _serialize_exception(e: ReconciliationException) -> dict[str, Any]:
    return {
        "id": e.id,
        "run_id": e.run_id,
        "exception_code": e.exception_code,
        "record_key": e.record_key,
        "source_type": e.source_type,
        "record_date": e.record_date,
        "amount": str(e.amount),
        "currency": e.currency,
        "counterparty": e.counterparty,
        "reason_code": e.reason_code,
        "severity": e.severity,
        "confidence": e.confidence,
        "explanation": e.explanation,
        "evidence": e.evidence,
        "closest_candidates": e.closest_candidates,
        "failed_validation_checks": e.failed_validation_checks,
        "suggested_action": e.suggested_action,
        "review_status": e.review_status,
        "reviewer_id": e.reviewer_id,
        "reviewer_note": e.reviewer_note,
        "resolved_at": e.resolved_at,
        "created_at": e.created_at,
    }
