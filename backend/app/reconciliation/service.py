"""Service layer bridging the ReconciliationPipeline with FinVoice PostgreSQL persistence and audit trails."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import (
    AuditLog,
    CanonicalTransaction,
    MultiSourceReconciliationRun,
    ReconciliationAIVerification,
    ReconciliationAuditEvent,
    ReconciliationDecision,
    ReconciliationEvalRun,
    ReconciliationException,
    ReconciliationSourceRecord,
)
from app.reconciliation.config import ReconciliationConfig, get_reconciliation_config
from app.reconciliation.evaluation import ReconciliationEvaluator
from app.reconciliation.ingestion import load_database_records_for_reconciliation
from app.reconciliation.pipeline import ReconciliationPipeline
from app.reconciliation.schemas import EvaluationMetrics, PipelineResult, ReviewStatus
from app.reconciliation.synthetic import SyntheticDataGenerator


def _compute_run_idempotency_key(
    name: str,
    source_mode: str,
    ledger_raw: list[dict[str, Any]],
    bank_raw: list[dict[str, Any]],
    invoice_raw: list[dict[str, Any]],
) -> str:
    payload = json.dumps(
        {
            "name": name,
            "source_mode": source_mode,
            "ledger": ledger_raw,
            "bank": bank_raw,
            "invoice": invoice_raw,
        },
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def execute_and_persist_reconciliation(
    db: Session,
    *,
    name: str,
    source_mode: str,
    ledger_raw: list[dict[str, Any]],
    bank_raw: list[dict[str, Any]],
    invoice_raw: list[dict[str, Any]],
    user_id: str | None = None,
    config_overrides: dict[str, Any] | None = None,
    idempotent: bool = False,
) -> dict[str, Any]:
    """Execute the multi-source reconciliation pipeline and persist all artifacts atomically."""
    idem_key = (
        _compute_run_idempotency_key(name, source_mode, ledger_raw, bank_raw, invoice_raw)
        if idempotent
        else None
    )
    if idem_key:
        existing = db.scalar(
            select(MultiSourceReconciliationRun).where(MultiSourceReconciliationRun.idempotency_key == idem_key)
        )
        if existing:
            return serialize_run_summary(existing, idempotent_hit=True)

    cfg = ReconciliationConfig.load(overrides=config_overrides) if config_overrides else get_reconciliation_config()
    pipeline = ReconciliationPipeline(config=cfg)
    result: PipelineResult = pipeline.run(ledger_raw, bank_raw, invoice_raw)

    acct = result.accounting_summary
    run_row = MultiSourceReconciliationRun(
        name=name,
        source_mode=source_mode,
        status="completed",
        idempotency_key=idem_key,
        ai_provider_mode=result.ai_provider_mode,
        ai_model=result.ai_model_used,
        processing_time_ms=result.processing_time_ms,
        total_records=len(result.records),
        exact_matches=result.exact_match_count,
        fuzzy_matches=result.fuzzy_match_count,
        ai_matches=result.ai_match_count,
        exceptions_count=len(result.exception_queue),
        superseded_count=len(result.superseded_decisions),
        total_source_value=acct.total_source_value if acct else Decimal("0.00"),
        total_canonical_value=acct.total_canonical_value if acct else Decimal("0.00"),
        matched_canonical_value=acct.matched_canonical_value if acct else Decimal("0.00"),
        unresolved_canonical_value=acct.unresolved_canonical_value if acct else Decimal("0.00"),
        duplicate_value=acct.duplicate_value if acct else Decimal("0.00"),
        ai_estimated_cost_usd=result.ai_estimated_cost_usd,
        config_snapshot=cfg.model_dump(mode="json"),
        summary_json={
            "accounting_summary": acct.model_dump(mode="json") if acct else {},
            "ai_invocations": result.ai_invocations,
            "ai_accepted": result.ai_accepted,
            "ai_rejected": result.ai_rejected,
            "ai_superseded_count": result.ai_superseded_count,
            "ai_validation_failed_count": result.ai_validation_failed_count,
            "ai_failed_count": result.ai_failed_count,
            "ai_total_latency_ms": result.ai_total_latency_ms,
            "critical_error_count": result.critical_error_count,
            "validation_failure_details": result.validation_failure_details,
        },
        created_by=user_id,
    )
    db.add(run_row)
    db.flush()

    for rec in result.records:
        db.add(
            ReconciliationSourceRecord(
                run_id=run_row.id,
                source_type=rec.source.value,
                external_id=rec.id,
                summary_key=rec.summary_key(),
                record_date=rec.date,
                amount=rec.amount,
                currency=rec.currency,
                counterparty=rec.counterparty,
                canonical_entity=rec.canonical_entity,
                reference_id=rec.reference_id,
                direction=rec.direction.value,
                status=rec.status.value,
                raw_data=rec.raw_data,
                normalization_notes=rec.normalization_notes,
            )
        )

    for grp in result.canonical_groups:
        db.add(
            CanonicalTransaction(
                run_id=run_row.id,
                canonical_key=grp.canonical_id,
                counterparty=grp.counterparty,
                canonical_entity=grp.canonical_entity,
                transaction_date=grp.transaction_date,
                canonical_amount=grp.canonical_amount,
                currency=grp.currency,
                reconciliation_status=grp.reconciliation_status,
                match_stage=grp.match_stage,
                confidence=grp.confidence,
                validation_passed=grp.validation_passed,
                is_duplicate=grp.is_duplicate,
                exception_reason=grp.exception_reason,
                ledger_record_ids=grp.ledger_record_ids,
                bank_record_ids=grp.bank_record_ids,
                invoice_record_ids=grp.invoice_record_ids,
                source_record_keys=grp.source_record_keys,
            )
        )

    for dec in [*result.decisions, *result.superseded_decisions]:
        db.add(
            ReconciliationDecision(
                run_id=run_row.id,
                record_key=dec.record_id,
                status=dec.status.value,
                stage_resolved=dec.stage_resolved,
                matched_with_ids=dec.matched_with_ids,
                confidence=dec.confidence,
                rationale=dec.rationale,
                exception_reason=dec.exception_reason.value if dec.exception_reason else None,
                validation_result=dec.validation_result.model_dump(mode="json") if dec.validation_result else None,
                raw_scores=dec.raw_scores,
                metadata_json=dec.metadata,
            )
        )

    for exc in result.exception_queue:
        db.add(
            ReconciliationException(
                run_id=run_row.id,
                exception_code=exc.exception_id,
                record_key=exc.record_id,
                source_type=exc.source,
                record_date=exc.date,
                amount=exc.amount,
                currency=exc.currency,
                counterparty=exc.counterparty,
                reason_code=exc.reason_code,
                severity=exc.severity,
                confidence=exc.confidence,
                explanation=exc.explanation,
                evidence=exc.evidence,
                closest_candidates=exc.closest_candidates,
                failed_validation_checks=exc.failed_validation_checks,
                suggested_action=exc.suggested_action,
                review_status=exc.review_status.value,
            )
        )

    for ai_v in result.ai_verifications:
        db.add(
            ReconciliationAIVerification(
                run_id=run_row.id,
                pair_key=ai_v["pair_key"],
                record_a_key=ai_v["record_a"],
                record_b_key=ai_v["record_b"],
                decision=ai_v["decision"],
                confidence=ai_v["confidence"],
                rationale=ai_v["rationale"],
                evidence=ai_v["evidence"],
                risk_flags=ai_v["risk_flags"],
                provider_mode=ai_v["provider_mode"],
                model_used=ai_v["model_used"],
                latency_ms=ai_v["latency_ms"],
                cost_usd=ai_v["cost_usd"],
            )
        )

    for entry in result.audit_trail.entries:
        db.add(
            ReconciliationAuditEvent(
                run_id=run_row.id,
                record_id=entry.record_id,
                stage=entry.stage,
                event=entry.event,
                decision=entry.decision,
                score=entry.score,
                threshold_applied=entry.threshold_applied,
                rationale=entry.rationale,
                input_state=entry.input_state,
                metadata_json=entry.metadata,
            )
        )

    db.add(
        AuditLog(
            user_id=user_id,
            action="multi_source_reconciliation_run",
            resource_type="reconciliation_run",
            resource_id=run_row.id,
            details={
                "name": name,
                "source_mode": source_mode,
                "total_records": len(result.records),
                "canonical_transactions": len(result.canonical_groups),
                "exceptions_count": len(result.exception_queue),
                "superseded_count": len(result.superseded_decisions),
            },
        )
    )
    db.flush()
    return serialize_run_summary(run_row)


def run_database_reconciliation(
    db: Session,
    *,
    name: str = "Live FinVoice Ledger-Bank-Invoice Reconciliation",
    user_id: str | None = None,
    config_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ledger_raw, bank_raw, invoice_raw = load_database_records_for_reconciliation(db)
    return execute_and_persist_reconciliation(
        db,
        name=name,
        source_mode="database",
        ledger_raw=ledger_raw,
        bank_raw=bank_raw,
        invoice_raw=invoice_raw,
        user_id=user_id,
        config_overrides=config_overrides,
    )


def run_synthetic_reconciliation_evaluation(
    db: Session,
    *,
    name: str = "Synthetic Reconciliation Benchmark",
    seed: int = 42,
    num_transactions: int = 40,
    user_id: str | None = None,
    config_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    gen = SyntheticDataGenerator(seed=seed)
    ds = gen.generate(num_transactions=num_transactions)
    cfg = ReconciliationConfig.load(overrides=config_overrides) if config_overrides else get_reconciliation_config()
    pipeline = ReconciliationPipeline(config=cfg)
    result = pipeline.run(ds.ledger_records, ds.bank_records, ds.invoice_records)
    evaluator = ReconciliationEvaluator(ds.ground_truth_store)
    metrics: EvaluationMetrics = evaluator.evaluate_pipeline_result(result, is_synthetic=True)

    run_summary = execute_and_persist_reconciliation(
        db,
        name=f"{name} (seed={seed})",
        source_mode="synthetic",
        ledger_raw=ds.ledger_records,
        bank_raw=ds.bank_records,
        invoice_raw=ds.invoice_records,
        user_id=user_id,
        config_overrides=config_overrides,
    )

    eval_row = ReconciliationEvalRun(
        run_id=run_summary["id"],
        name=name,
        seed=seed,
        num_transactions=num_transactions,
        is_synthetic=True,
        precision=metrics.precision,
        recall=metrics.recall,
        f1_score=metrics.f1_score,
        candidate_recall=metrics.raw_candidate_recall,
        exact_match_coverage=metrics.exact_match_coverage,
        ai_acceptance_rate=metrics.ai_acceptance_rate,
        duplicate_escape_rate=metrics.duplicate_escape_rate,
        critical_error_rate=metrics.critical_error_rate,
        silent_drop_count=metrics.silent_drop_count,
        metrics_json=metrics.to_dict(),
        created_by=user_id,
    )
    db.add(eval_row)
    db.flush()

    return {
        "evaluation_id": eval_row.id,
        "run_id": run_summary["id"],
        "is_synthetic_benchmark": True,
        "seed": seed,
        "num_transactions": num_transactions,
        "metrics": metrics.to_dict(),
        "run_summary": run_summary,
    }


def resolve_exception_item(
    db: Session,
    *,
    exception_id: str,
    review_status: ReviewStatus,
    reviewer_id: str,
    reviewer_note: str,
) -> ReconciliationException:
    exc = db.get(ReconciliationException, exception_id)
    if not exc:
        raise ValueError(f"ReconciliationException '{exception_id}' not found.")
    exc.review_status = review_status.value
    exc.reviewer_id = reviewer_id
    exc.reviewer_note = reviewer_note
    exc.resolved_at = datetime.now(timezone.utc) if review_status in {ReviewStatus.RESOLVED, ReviewStatus.DISMISSED} else None
    db.add(
        AuditLog(
            user_id=reviewer_id,
            action="reconciliation_exception_reviewed",
            resource_type="reconciliation_exception",
            resource_id=exc.id,
            details={
                "exception_code": exc.exception_code,
                "record_key": exc.record_key,
                "review_status": review_status.value,
                "reviewer_note": reviewer_note,
            },
        )
    )
    db.flush()
    return exc


def serialize_run_summary(run: MultiSourceReconciliationRun, idempotent_hit: bool = False) -> dict[str, Any]:
    return {
        "id": run.id,
        "name": run.name,
        "source_mode": run.source_mode,
        "status": run.status,
        "idempotent_hit": idempotent_hit,
        "ai_provider_mode": run.ai_provider_mode,
        "ai_model": run.ai_model,
        "processing_time_ms": run.processing_time_ms,
        "total_records": run.total_records,
        "exact_matches": run.exact_matches,
        "fuzzy_matches": run.fuzzy_matches,
        "ai_matches": run.ai_matches,
        "exceptions_count": run.exceptions_count,
        "superseded_count": run.superseded_count,
        "total_source_value": str(run.total_source_value),
        "total_canonical_value": str(run.total_canonical_value),
        "matched_canonical_value": str(run.matched_canonical_value),
        "unresolved_canonical_value": str(run.unresolved_canonical_value),
        "duplicate_value": str(run.duplicate_value),
        "ai_estimated_cost_usd": run.ai_estimated_cost_usd,
        "summary_json": run.summary_json,
        "created_at": run.created_at,
    }
