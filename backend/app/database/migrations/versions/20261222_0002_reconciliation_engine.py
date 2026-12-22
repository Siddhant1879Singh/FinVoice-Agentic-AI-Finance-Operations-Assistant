"""Add multi-source reconciliation engine tables.

Revision ID: 20261222_0002
Revises: 20261127_0001
Create Date: 2026-12-22 12:30:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261222_0002"
down_revision: Union[str, None] = "20261127_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "reconciliation_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("source_mode", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("ai_provider_mode", sa.String(length=32), nullable=False),
        sa.Column("ai_model", sa.String(length=80), nullable=False),
        sa.Column("processing_time_ms", sa.Float(), nullable=False),
        sa.Column("total_records", sa.Integer(), nullable=False),
        sa.Column("exact_matches", sa.Integer(), nullable=False),
        sa.Column("fuzzy_matches", sa.Integer(), nullable=False),
        sa.Column("ai_matches", sa.Integer(), nullable=False),
        sa.Column("exceptions_count", sa.Integer(), nullable=False),
        sa.Column("superseded_count", sa.Integer(), nullable=False),
        sa.Column("total_source_value", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("total_canonical_value", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("matched_canonical_value", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("unresolved_canonical_value", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("duplicate_value", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("ai_estimated_cost_usd", sa.Float(), nullable=False),
        sa.Column("config_snapshot", sa.JSON(), nullable=False),
        sa.Column("summary_json", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index("ix_recon_runs_created_at", "reconciliation_runs", ["created_at"])
    op.create_index("ix_recon_runs_status", "reconciliation_runs", ["status"])

    op.create_table(
        "reconciliation_source_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("source_type", sa.String(length=16), nullable=False),
        sa.Column("external_id", sa.String(length=120), nullable=False),
        sa.Column("summary_key", sa.String(length=160), nullable=False),
        sa.Column("record_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("counterparty", sa.String(length=255), nullable=False),
        sa.Column("canonical_entity", sa.String(length=255), nullable=True),
        sa.Column("reference_id", sa.String(length=120), nullable=True),
        sa.Column("direction", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("raw_data", sa.JSON(), nullable=False),
        sa.Column("normalization_notes", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["reconciliation_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recon_src_run_id", "reconciliation_source_records", ["run_id"])
    op.create_index("ix_recon_src_summary_key", "reconciliation_source_records", ["summary_key"])

    op.create_table(
        "canonical_transactions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("canonical_key", sa.String(length=64), nullable=False),
        sa.Column("counterparty", sa.String(length=255), nullable=False),
        sa.Column("canonical_entity", sa.String(length=255), nullable=True),
        sa.Column("transaction_date", sa.Date(), nullable=False),
        sa.Column("canonical_amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("reconciliation_status", sa.String(length=32), nullable=False),
        sa.Column("match_stage", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("validation_passed", sa.Boolean(), nullable=False),
        sa.Column("is_duplicate", sa.Boolean(), nullable=False),
        sa.Column("exception_reason", sa.String(length=64), nullable=True),
        sa.Column("ledger_record_ids", sa.JSON(), nullable=False),
        sa.Column("bank_record_ids", sa.JSON(), nullable=False),
        sa.Column("invoice_record_ids", sa.JSON(), nullable=False),
        sa.Column("source_record_keys", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["reconciliation_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_canon_tx_run_id", "canonical_transactions", ["run_id"])
    op.create_index("ix_canon_tx_status", "canonical_transactions", ["reconciliation_status"])
    op.create_index("ix_canon_tx_date", "canonical_transactions", ["transaction_date"])

    op.create_table(
        "reconciliation_decisions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("record_key", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("stage_resolved", sa.String(length=32), nullable=True),
        sa.Column("matched_with_ids", sa.JSON(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("exception_reason", sa.String(length=64), nullable=True),
        sa.Column("validation_result", sa.JSON(), nullable=True),
        sa.Column("raw_scores", sa.JSON(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["reconciliation_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recon_dec_run_id", "reconciliation_decisions", ["run_id"])
    op.create_index("ix_recon_dec_status", "reconciliation_decisions", ["status"])

    op.create_table(
        "reconciliation_exceptions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("exception_code", sa.String(length=120), nullable=False),
        sa.Column("record_key", sa.String(length=160), nullable=False),
        sa.Column("source_type", sa.String(length=16), nullable=False),
        sa.Column("record_date", sa.String(length=32), nullable=False),
        sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("counterparty", sa.String(length=255), nullable=False),
        sa.Column("reason_code", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("closest_candidates", sa.JSON(), nullable=False),
        sa.Column("failed_validation_checks", sa.JSON(), nullable=False),
        sa.Column("suggested_action", sa.Text(), nullable=False),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("reviewer_id", sa.String(length=36), nullable=True),
        sa.Column("reviewer_note", sa.Text(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["run_id"], ["reconciliation_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recon_exc_run_id", "reconciliation_exceptions", ["run_id"])
    op.create_index("ix_recon_exc_reason", "reconciliation_exceptions", ["reason_code"])
    op.create_index("ix_recon_exc_review_status", "reconciliation_exceptions", ["review_status"])

    op.create_table(
        "reconciliation_ai_verifications",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("pair_key", sa.String(length=255), nullable=False),
        sa.Column("record_a_key", sa.String(length=160), nullable=False),
        sa.Column("record_b_key", sa.String(length=160), nullable=False),
        sa.Column("decision", sa.String(length=24), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("risk_flags", sa.JSON(), nullable=False),
        sa.Column("provider_mode", sa.String(length=32), nullable=False),
        sa.Column("model_used", sa.String(length=80), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=False),
        sa.Column("cost_usd", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["reconciliation_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recon_ai_run_id", "reconciliation_ai_verifications", ["run_id"])

    op.create_table(
        "reconciliation_audit_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("record_id", sa.String(length=160), nullable=False),
        sa.Column("stage", sa.String(length=48), nullable=False),
        sa.Column("event", sa.String(length=64), nullable=False),
        sa.Column("decision", sa.String(length=48), nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("threshold_applied", sa.Float(), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("input_state", sa.JSON(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["reconciliation_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recon_audit_run_id", "reconciliation_audit_events", ["run_id"])
    op.create_index("ix_recon_audit_stage", "reconciliation_audit_events", ["stage"])

    op.create_table(
        "reconciliation_eval_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("num_transactions", sa.Integer(), nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False),
        sa.Column("precision", sa.Float(), nullable=False),
        sa.Column("recall", sa.Float(), nullable=False),
        sa.Column("f1_score", sa.Float(), nullable=False),
        sa.Column("candidate_recall", sa.Float(), nullable=False),
        sa.Column("exact_match_coverage", sa.Float(), nullable=False),
        sa.Column("ai_acceptance_rate", sa.Float(), nullable=False),
        sa.Column("duplicate_escape_rate", sa.Float(), nullable=False),
        sa.Column("critical_error_rate", sa.Float(), nullable=False),
        sa.Column("silent_drop_count", sa.Integer(), nullable=False),
        sa.Column("metrics_json", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["run_id"], ["reconciliation_runs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("reconciliation_eval_runs")
    op.drop_table("reconciliation_audit_events")
    op.drop_table("reconciliation_ai_verifications")
    op.drop_table("reconciliation_exceptions")
    op.drop_table("reconciliation_decisions")
    op.drop_table("canonical_transactions")
    op.drop_table("reconciliation_source_records")
    op.drop_table("reconciliation_runs")
