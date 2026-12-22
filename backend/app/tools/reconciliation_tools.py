"""Permissioned LangGraph tools for querying and running multi-source reconciliation."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import (
    CanonicalTransaction,
    MultiSourceReconciliationRun,
    ReconciliationDecision,
    ReconciliationException,
)
from app.reconciliation.service import run_database_reconciliation, serialize_run_summary
from app.tools.base import RegisteredTool, tool_registry


class LatestReconSummaryInput(BaseModel):
    run_id: str | None = None


class LatestReconSummaryOutput(BaseModel):
    has_run: bool
    run: dict[str, Any] | None = None


def handle_get_latest_reconciliation_summary(
    db: Session, params: LatestReconSummaryInput, _ctx: dict[str, Any]
) -> LatestReconSummaryOutput:
    run = (
        db.get(MultiSourceReconciliationRun, params.run_id)
        if params.run_id
        else db.scalar(select(MultiSourceReconciliationRun).order_by(MultiSourceReconciliationRun.created_at.desc()).limit(1))
    )
    if not run:
        return LatestReconSummaryOutput(has_run=False, run=None)
    return LatestReconSummaryOutput(has_run=True, run=serialize_run_summary(run))


class QueryCanonicalTxInput(BaseModel):
    status: str | None = None
    counterparty: str | None = None
    limit: int = Field(default=15, ge=1, le=50)


class QueryCanonicalTxOutput(BaseModel):
    count: int
    transactions: list[dict[str, Any]]


def handle_query_canonical_transactions(
    db: Session, params: QueryCanonicalTxInput, _ctx: dict[str, Any]
) -> QueryCanonicalTxOutput:
    latest_run = db.scalar(
        select(MultiSourceReconciliationRun).order_by(MultiSourceReconciliationRun.created_at.desc()).limit(1)
    )
    if not latest_run:
        return QueryCanonicalTxOutput(count=0, transactions=[])

    stmt = select(CanonicalTransaction).where(CanonicalTransaction.run_id == latest_run.id)
    if params.status:
        stmt = stmt.where(CanonicalTransaction.reconciliation_status == params.status.upper())
    if params.counterparty:
        stmt = stmt.where(CanonicalTransaction.counterparty.ilike(f"%{params.counterparty.strip()}%"))

    rows = db.scalars(stmt.order_by(CanonicalTransaction.transaction_date.desc()).limit(params.limit)).all()
    return QueryCanonicalTxOutput(
        count=len(rows),
        transactions=[
            {
                "canonical_key": r.canonical_key,
                "counterparty": r.counterparty,
                "transaction_date": r.transaction_date.isoformat(),
                "canonical_amount": str(r.canonical_amount),
                "currency": r.currency,
                "reconciliation_status": r.reconciliation_status,
                "match_stage": r.match_stage,
                "confidence": r.confidence,
                "ledger_record_ids": r.ledger_record_ids,
                "bank_record_ids": r.bank_record_ids,
                "invoice_record_ids": r.invoice_record_ids,
                "exception_reason": r.exception_reason,
            }
            for r in rows
        ],
    )


class QueryReconExceptionsInput(BaseModel):
    reason_code: str | None = None
    source_type: str | None = None
    review_status: str | None = None
    limit: int = Field(default=15, ge=1, le=50)


class QueryReconExceptionsOutput(BaseModel):
    count: int
    exceptions: list[dict[str, Any]]


def handle_query_reconciliation_exceptions(
    db: Session, params: QueryReconExceptionsInput, _ctx: dict[str, Any]
) -> QueryReconExceptionsOutput:
    stmt = select(ReconciliationException)
    if params.reason_code:
        stmt = stmt.where(ReconciliationException.reason_code == params.reason_code.upper())
    if params.source_type:
        stmt = stmt.where(ReconciliationException.source_type == params.source_type.upper())
    if params.review_status:
        stmt = stmt.where(ReconciliationException.review_status == params.review_status.upper())

    rows = db.scalars(stmt.order_by(ReconciliationException.created_at.desc()).limit(params.limit)).all()
    return QueryReconExceptionsOutput(
        count=len(rows),
        exceptions=[
            {
                "exception_code": e.exception_code,
                "record_key": e.record_key,
                "source_type": e.source_type,
                "amount": str(e.amount),
                "currency": e.currency,
                "counterparty": e.counterparty,
                "reason_code": e.reason_code,
                "severity": e.severity,
                "explanation": e.explanation,
                "failed_validation_checks": e.failed_validation_checks,
                "suggested_action": e.suggested_action,
                "review_status": e.review_status,
            }
            for e in rows
        ],
    )


class QuerySupersededInput(BaseModel):
    limit: int = Field(default=15, ge=1, le=50)


class QuerySupersededOutput(BaseModel):
    count: int
    proposals: list[dict[str, Any]]


def handle_query_superseded_proposals(
    db: Session, params: QuerySupersededInput, _ctx: dict[str, Any]
) -> QuerySupersededOutput:
    rows = db.scalars(
        select(ReconciliationDecision)
        .where(ReconciliationDecision.status == "SUPERSEDED")
        .limit(params.limit)
    ).all()
    return QuerySupersededOutput(
        count=len(rows),
        proposals=[
            {
                "record_key": r.record_key,
                "stage_resolved": r.stage_resolved,
                "matched_with_ids": r.matched_with_ids,
                "confidence": r.confidence,
                "rationale": r.rationale,
                "winning_candidate": (r.metadata_json or {}).get("winning_candidate"),
                "conflicting_record": (r.metadata_json or {}).get("conflicting_record"),
            }
            for r in rows
        ],
    )


class RunMultiSourceReconInput(BaseModel):
    name: str = "AI Assistant Triggered Reconciliation"


class RunMultiSourceReconOutput(BaseModel):
    run: dict[str, Any]


def handle_run_multi_source_reconciliation(
    db: Session, params: RunMultiSourceReconInput, ctx: dict[str, Any]
) -> RunMultiSourceReconOutput:
    res = run_database_reconciliation(db, name=params.name, user_id=ctx.get("user_id"))
    return RunMultiSourceReconOutput(run=res)


def register_reconciliation_tools() -> None:
    tool_registry.register(
        RegisteredTool(
            name="get_latest_reconciliation_summary",
            description="Retrieve the latest multi-source reconciliation run summary, canonical totals, and match counts.",
            is_write=False,
            input_schema=LatestReconSummaryInput,
            output_schema=LatestReconSummaryOutput,
            handler=handle_get_latest_reconciliation_summary,
        )
    )
    tool_registry.register(
        RegisteredTool(
            name="query_canonical_transactions",
            description="Query canonical de-duplicated business transactions and their linked ledger, bank, and invoice records.",
            is_write=False,
            input_schema=QueryCanonicalTxInput,
            output_schema=QueryCanonicalTxOutput,
            handler=handle_query_canonical_transactions,
        )
    )
    tool_registry.register(
        RegisteredTool(
            name="query_reconciliation_exceptions",
            description="Query multi-source reconciliation exceptions, failed validation checks, and escalation evidence.",
            is_write=False,
            input_schema=QueryReconExceptionsInput,
            output_schema=QueryReconExceptionsOutput,
            handler=handle_query_reconciliation_exceptions,
        )
    )
    tool_registry.register(
        RegisteredTool(
            name="query_superseded_proposals",
            description="Query competing reconciliation match proposals that were explicitly marked SUPERSEDED.",
            is_write=False,
            input_schema=QuerySupersededInput,
            output_schema=QuerySupersededOutput,
            handler=handle_query_superseded_proposals,
        )
    )
    tool_registry.register(
        RegisteredTool(
            name="run_multi_source_reconciliation",
            description="Run deterministic + AI-assisted multi-source reconciliation across Ledger, Bank, and Invoice records.",
            is_write=True,
            input_schema=RunMultiSourceReconInput,
            output_schema=RunMultiSourceReconOutput,
            handler=handle_run_multi_source_reconciliation,
        )
    )
