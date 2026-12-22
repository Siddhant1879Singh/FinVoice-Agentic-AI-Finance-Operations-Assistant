"""Typed domain schemas for FinVoice multi-source reconciliation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import datetime as dt
from decimal import Decimal
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class SourceType(str, Enum):
    LEDGER = "LEDGER"
    BANK = "BANK"
    INVOICE = "INVOICE"


class RecordStatus(str, Enum):
    UNPROCESSED = "UNPROCESSED"
    EXACT_MATCHED = "EXACT_MATCHED"
    FUZZY_MATCHED = "FUZZY_MATCHED"
    AI_MATCHED = "AI_MATCHED"
    RESOLVED = "RESOLVED"
    EXCEPTION = "EXCEPTION"


class TransactionDirection(str, Enum):
    DEBIT = "DEBIT"
    CREDIT = "CREDIT"


class MatchStage(str, Enum):
    EXACT = "EXACT"
    FUZZY_DIRECT = "FUZZY_DIRECT"
    AI_VERIFIED = "AI_VERIFIED"
    UNMATCHED = "UNMATCHED"


class ResolutionStatus(str, Enum):
    RESOLVED = "RESOLVED"
    EXCEPTION = "EXCEPTION"
    SUPERSEDED = "SUPERSEDED"


class ExceptionReason(str, Enum):
    NO_CANDIDATE = "NO_CANDIDATE"
    AMBIGUOUS = "AMBIGUOUS"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    LIKELY_DUPLICATE = "LIKELY_DUPLICATE"
    SOURCE_MISSING = "SOURCE_MISSING"
    VALIDATION_FAILED = "VALIDATION_FAILED"
    SUPERSEDED = "SUPERSEDED"


class ReviewStatus(str, Enum):
    OPEN = "OPEN"
    IN_REVIEW = "IN_REVIEW"
    RESOLVED = "RESOLVED"
    DISMISSED = "DISMISSED"


class NormalizedRecord(BaseModel):
    id: str
    source: SourceType
    date: dt.date
    amount: Decimal
    currency: str = "USD"
    counterparty: str
    direction: TransactionDirection = TransactionDirection.DEBIT
    reference_id: str | None = None
    canonical_entity: str | None = None
    raw_data: dict[str, Any] = Field(default_factory=dict)
    status: RecordStatus = RecordStatus.UNPROCESSED
    normalization_notes: list[str] = Field(default_factory=list)

    def summary_key(self) -> str:
        return f"{self.source.value}:{self.id}"


class FeatureScores(BaseModel):
    name_similarity: float
    amount_proximity: float
    date_proximity: float
    composite_score: float
    amount_diff: Decimal
    date_diff_days: int


class CandidatePair(BaseModel):
    record_a: NormalizedRecord
    record_b: NormalizedRecord
    score: float
    feature_scores: FeatureScores
    matched_on: list[str]
    stage: MatchStage
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def pair_key(self) -> str:
        return "::".join(sorted([self.record_a.summary_key(), self.record_b.summary_key()]))


class MatchProposal(BaseModel):
    pair: CandidatePair
    proposed_by: MatchStage
    confidence: float
    rationale: str


class ValidationResult(BaseModel):
    is_valid: bool
    failed_checks: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)


class Decision(BaseModel):
    record_id: str
    status: ResolutionStatus
    stage_resolved: str | None = None
    matched_with_ids: list[str] = Field(default_factory=list)
    confidence: float
    rationale: str
    exception_reason: ExceptionReason | None = None
    validation_result: ValidationResult | None = None
    raw_scores: dict[str, float] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)


class HumanEscalationItem(BaseModel):
    exception_id: str
    record_id: str
    source: str
    source_record_ids: list[str] = Field(default_factory=list)
    date: str
    amount: Decimal
    currency: str
    counterparty: str
    reason_code: str
    severity: str = "medium"
    confidence: float
    explanation: str
    evidence: list[str] = Field(default_factory=list)
    closest_candidates: list[dict[str, Any]] = Field(default_factory=list)
    failed_validation_checks: list[str] = Field(default_factory=list)
    suggested_action: str = ""
    review_status: ReviewStatus = ReviewStatus.OPEN
    stage: str = "EXCEPTION_INVESTIGATION"


class CanonicalTransactionGroup(BaseModel):
    canonical_id: str
    counterparty: str
    canonical_entity: str | None = None
    transaction_date: dt.date
    canonical_amount: Decimal
    currency: str
    source_record_keys: list[str]
    ledger_record_ids: list[str] = Field(default_factory=list)
    bank_record_ids: list[str] = Field(default_factory=list)
    invoice_record_ids: list[str] = Field(default_factory=list)
    reconciliation_status: str  # FULLY_RECONCILED | PARTIALLY_RECONCILED | UNRESOLVED
    match_stage: str
    confidence: float
    validation_passed: bool = True
    is_duplicate: bool = False
    exception_reason: str | None = None


class CanonicalAccountingSummary(BaseModel):
    total_source_records: int
    canonical_transactions: int
    fully_reconciled_transactions: int
    partially_reconciled_transactions: int
    unresolved_transactions: int
    source_record_value_by_currency: dict[str, Decimal] = Field(default_factory=dict)
    canonical_value_by_currency: dict[str, Decimal] = Field(default_factory=dict)
    matched_canonical_value_by_currency: dict[str, Decimal] = Field(default_factory=dict)
    unresolved_canonical_value_by_currency: dict[str, Decimal] = Field(default_factory=dict)
    duplicate_value_by_currency: dict[str, Decimal] = Field(default_factory=dict)
    exception_value_by_currency: dict[str, Decimal] = Field(default_factory=dict)
    # Scalar totals for single-currency or aggregate reporting
    total_source_value: Decimal = Decimal("0.00")
    total_canonical_value: Decimal = Decimal("0.00")
    matched_canonical_value: Decimal = Decimal("0.00")
    unresolved_canonical_value: Decimal = Decimal("0.00")
    duplicate_value: Decimal = Decimal("0.00")
    exception_value: Decimal = Decimal("0.00")


class AuditEntry(BaseModel):
    timestamp: dt.datetime = Field(default_factory=lambda: dt.datetime.now(dt.timezone.utc))
    record_id: str
    stage: str
    event: str
    input_state: dict[str, Any] = Field(default_factory=dict)
    decision: str
    score: float | None = None
    threshold_applied: float | None = None
    rationale: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class AuditTrail(BaseModel):
    entries: list[AuditEntry] = Field(default_factory=list)

    def append(self, entry: AuditEntry) -> None:
        self.entries.append(entry)

    def for_record(self, record_id: str) -> list[AuditEntry]:
        return [entry for entry in self.entries if entry.record_id == record_id]

    def for_stage(self, stage: str) -> list[AuditEntry]:
        return [entry for entry in self.entries if entry.stage == stage]


class PipelineResult(BaseModel):
    records: list[NormalizedRecord]
    decisions: list[Decision]
    audit_trail: AuditTrail
    processing_time_ms: float

    exact_match_count: int = 0
    fuzzy_match_count: int = 0
    ai_match_count: int = 0
    ai_invocations: int = 0
    ai_accepted: int = 0
    ai_rejected: int = 0
    ai_superseded_count: int = 0
    ai_validation_failed_count: int = 0
    ai_failed_count: int = 0
    ai_provider_mode: str = "MOCK"
    ai_model_used: str = "mock-deterministic-v1"
    ai_total_latency_ms: float = 0.0
    ai_estimated_cost_usd: float = 0.0

    raw_candidate_pair_keys: list[tuple[str, str]] = Field(default_factory=list)
    exact_match_pair_keys: list[tuple[str, str]] = Field(default_factory=list)
    ai_candidate_pair_keys: list[tuple[str, str]] = Field(default_factory=list)
    ai_verified_pair_keys: list[tuple[str, str]] = Field(default_factory=list)

    validation_failure_details: list[dict[str, Any]] = Field(default_factory=list)
    critical_error_count: int = 0

    superseded_decisions: list[Decision] = Field(default_factory=list)
    exception_queue: list[HumanEscalationItem] = Field(default_factory=list)
    canonical_groups: list[CanonicalTransactionGroup] = Field(default_factory=list)
    accounting_summary: CanonicalAccountingSummary | None = None
    ai_verifications: list[dict[str, Any]] = Field(default_factory=list)


@dataclass(frozen=True)
class GroundTruthTransaction:
    gt_id: str
    date: dt.date
    base_amount: Decimal
    base_currency: str
    canonical_counterparty: str
    category: str
    description: str
    source_record_ids: dict[str, list[str]] = field(default_factory=dict)


class GroundTruthStore:
    def __init__(self) -> None:
        self._transactions: dict[str, GroundTruthTransaction] = {}
        self._record_to_gt: dict[tuple[str, str], str] = {}

    def add_transaction(self, tx: GroundTruthTransaction) -> None:
        self._transactions[tx.gt_id] = tx
        for source, ids in tx.source_record_ids.items():
            for record_id in ids:
                self._record_to_gt[(source, record_id)] = tx.gt_id

    def get_gt_id(self, source: str, record_id: str) -> str | None:
        return self._record_to_gt.get((source, record_id))

    def get_transaction(self, gt_id: str) -> GroundTruthTransaction | None:
        return self._transactions.get(gt_id)

    def is_true_match(self, src_a: str, id_a: str, src_b: str, id_b: str) -> bool:
        gt_a = self.get_gt_id(src_a, id_a)
        gt_b = self.get_gt_id(src_b, id_b)
        return bool(gt_a and gt_b and gt_a == gt_b)

    def get_all_ground_truth_pairs(self) -> set[tuple[str, str]]:
        pairs: set[tuple[str, str]] = set()
        for tx in self._transactions.values():
            all_records = []
            for src, ids in tx.source_record_ids.items():
                for rid in ids:
                    all_records.append(f"{src}:{rid}")
            for i in range(len(all_records)):
                for j in range(i + 1, len(all_records)):
                    pairs.add(tuple(sorted([all_records[i], all_records[j]])))
        return pairs

    @property
    def total_transactions(self) -> int:
        return len(self._transactions)


@dataclass
class EvaluationMetrics:
    total_records: int = 0
    total_ground_truth_pairs: int = 0
    proposed_pairs_count: int = 0

    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0
    true_negatives: int = 0
    precision: float = 0.0
    recall: float = 0.0
    f1_score: float = 0.0
    raw_candidate_recall: float = 0.0
    exact_match_coverage: float = 0.0
    fuzzy_resolution_coverage: float = 0.0
    ai_resolution_coverage: float = 0.0
    final_reconciliation_recall: float = 0.0
    candidate_recall: float = 0.0
    false_match_rate: float = 0.0

    match_rate: float = 0.0
    exact_matches_count: int = 0
    fuzzy_matches_count: int = 0
    auto_resolution_rate: float = 0.0
    auto_resolution_precision: float = 0.0
    auto_resolution_recall: float = 0.0

    ai_matches_count: int = 0
    ai_invocations_count: int = 0
    ai_accepted_count: int = 0
    ai_rejected_count: int = 0
    ai_validation_failed_count: int = 0
    ai_superseded_count: int = 0
    ai_failed_count: int = 0
    ai_committed_count: int = 0
    ai_provider_mode: str = "MOCK"
    ai_model: str = "gemini-2.0-flash"
    ai_latency_ms: float = 0.0
    ai_estimated_cost_usd: float = 0.0
    ai_usage_rate: float = 0.0
    ai_acceptance_rate: float = 0.0
    ai_commitment_rate: float = 0.0
    ai_supersession_rate: float = 0.0
    ai_validation_failure_rate: float = 0.0
    ai_recommendation_precision: float = 0.0
    ai_precision: float = 0.0
    ai_recall: float = 0.0

    automation_rate: float = 0.0
    exceptions_count: int = 0
    superseded_count: int = 0
    validation_failed_count: int = 0
    exceptions_by_reason: dict[str, int] = field(default_factory=dict)

    total_value: float = 0.0
    matched_value: float = 0.0
    exception_value: float = 0.0
    incorrectly_matched_value: float = 0.0
    value_reconciliation_rate: float = 0.0

    canonical_transactions: int = 0
    fully_reconciled_transactions: int = 0
    partially_reconciled_transactions: int = 0
    unresolved_transactions: int = 0
    total_canonical_value: float = 0.0
    matched_canonical_value: float = 0.0
    unresolved_canonical_value: float = 0.0
    duplicate_value: float = 0.0

    duplicate_escape_rate: float = 0.0
    critical_error_rate: float = 0.0
    silent_drop_count: int = 0

    processing_time_ms: float = 0.0
    throughput_records_per_sec: float = 0.0
    is_synthetic_benchmark: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
