"""SQLAlchemy ORM models for FinVoice 2.0 Multi-Source Reconciliation Engine."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, generate_uuid, utcnow


class MultiSourceReconciliationRun(Base):
    __tablename__ = "reconciliation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="csv")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    ai_provider_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="MOCK")
    ai_model: Mapped[str] = mapped_column(String(80), nullable=False, default="mock-deterministic-v1")
    processing_time_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    exact_matches: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fuzzy_matches: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ai_matches: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    exceptions_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    superseded_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_source_value: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False, default=Decimal("0.00"))
    total_canonical_value: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False, default=Decimal("0.00"))
    matched_canonical_value: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False, default=Decimal("0.00"))
    unresolved_canonical_value: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False, default=Decimal("0.00"))
    duplicate_value: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False, default=Decimal("0.00"))
    ai_estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    config_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    summary_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    source_records = relationship("ReconciliationSourceRecord", back_populates="run", cascade="all, delete-orphan")
    canonical_transactions = relationship("CanonicalTransaction", back_populates="run", cascade="all, delete-orphan")
    decisions = relationship("ReconciliationDecision", back_populates="run", cascade="all, delete-orphan")
    exceptions = relationship("ReconciliationException", back_populates="run", cascade="all, delete-orphan")
    ai_verifications = relationship("ReconciliationAIVerification", back_populates="run", cascade="all, delete-orphan")
    audit_events = relationship("ReconciliationAuditEvent", back_populates="run", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_recon_runs_created_at", "created_at"),
        Index("ix_recon_runs_status", "status"),
    )


class ReconciliationSourceRecord(Base):
    __tablename__ = "reconciliation_source_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), nullable=False
    )
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    external_id: Mapped[str] = mapped_column(String(120), nullable=False)
    summary_key: Mapped[str] = mapped_column(String(160), nullable=False)
    record_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")
    counterparty: Mapped[str] = mapped_column(String(255), nullable=False)
    canonical_entity: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reference_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    direction: Mapped[str] = mapped_column(String(16), nullable=False, default="DEBIT")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="UNPROCESSED")
    raw_data: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    normalization_notes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    run = relationship("MultiSourceReconciliationRun", back_populates="source_records")

    __table_args__ = (
        Index("ix_recon_src_run_id", "run_id"),
        Index("ix_recon_src_summary_key", "summary_key"),
    )


class CanonicalTransaction(Base):
    __tablename__ = "canonical_transactions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), nullable=False
    )
    canonical_key: Mapped[str] = mapped_column(String(64), nullable=False)
    counterparty: Mapped[str] = mapped_column(String(255), nullable=False)
    canonical_entity: Mapped[str | None] = mapped_column(String(255), nullable=True)
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False)
    canonical_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")
    reconciliation_status: Mapped[str] = mapped_column(String(32), nullable=False)
    match_stage: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    validation_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    exception_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ledger_record_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    bank_record_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    invoice_record_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    source_record_keys: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    run = relationship("MultiSourceReconciliationRun", back_populates="canonical_transactions")

    __table_args__ = (
        Index("ix_canon_tx_run_id", "run_id"),
        Index("ix_canon_tx_status", "reconciliation_status"),
        Index("ix_canon_tx_date", "transaction_date"),
    )


class ReconciliationDecision(Base):
    __tablename__ = "reconciliation_decisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), nullable=False
    )
    record_key: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    stage_resolved: Mapped[str | None] = mapped_column(String(32), nullable=True)
    matched_with_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    exception_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    validation_result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    raw_scores: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    run = relationship("MultiSourceReconciliationRun", back_populates="decisions")

    __table_args__ = (
        Index("ix_recon_dec_run_id", "run_id"),
        Index("ix_recon_dec_status", "status"),
    )


class ReconciliationException(Base):
    __tablename__ = "reconciliation_exceptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), nullable=False
    )
    exception_code: Mapped[str] = mapped_column(String(120), nullable=False)
    record_key: Mapped[str] = mapped_column(String(160), nullable=False)
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    record_date: Mapped[str] = mapped_column(String(32), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    counterparty: Mapped[str] = mapped_column(String(255), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    closest_candidates: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    failed_validation_checks: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    suggested_action: Mapped[str] = mapped_column(Text, nullable=False, default="")
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="OPEN")
    reviewer_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewer_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    run = relationship("MultiSourceReconciliationRun", back_populates="exceptions")

    __table_args__ = (
        Index("ix_recon_exc_run_id", "run_id"),
        Index("ix_recon_exc_reason", "reason_code"),
        Index("ix_recon_exc_review_status", "review_status"),
    )


class ReconciliationAIVerification(Base):
    __tablename__ = "reconciliation_ai_verifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), nullable=False
    )
    pair_key: Mapped[str] = mapped_column(String(255), nullable=False)
    record_a_key: Mapped[str] = mapped_column(String(160), nullable=False)
    record_b_key: Mapped[str] = mapped_column(String(160), nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    risk_flags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    provider_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    model_used: Mapped[str] = mapped_column(String(80), nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    run = relationship("MultiSourceReconciliationRun", back_populates="ai_verifications")

    __table_args__ = (Index("ix_recon_ai_run_id", "run_id"),)


class ReconciliationAuditEvent(Base):
    __tablename__ = "reconciliation_audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), nullable=False
    )
    record_id: Mapped[str] = mapped_column(String(160), nullable=False)
    stage: Mapped[str] = mapped_column(String(48), nullable=False)
    event: Mapped[str] = mapped_column(String(64), nullable=False)
    decision: Mapped[str] = mapped_column(String(48), nullable=False)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    threshold_applied: Mapped[float | None] = mapped_column(Float, nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_state: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    run = relationship("MultiSourceReconciliationRun", back_populates="audit_events")

    __table_args__ = (
        Index("ix_recon_audit_run_id", "run_id"),
        Index("ix_recon_audit_stage", "stage"),
    )


class ReconciliationEvalRun(Base):
    __tablename__ = "reconciliation_eval_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("reconciliation_runs.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    seed: Mapped[int] = mapped_column(Integer, nullable=False, default=42)
    num_transactions: Mapped[int] = mapped_column(Integer, nullable=False, default=40)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    precision: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    recall: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    f1_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    candidate_recall: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    exact_match_coverage: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    ai_acceptance_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    duplicate_escape_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    critical_error_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    silent_drop_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    metrics_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
