"""Exception investigation, reason-code assignment, and actionable escalation packaging."""

from __future__ import annotations

from decimal import Decimal

from app.reconciliation.schemas import (
    CandidatePair,
    Decision,
    ExceptionReason,
    HumanEscalationItem,
    NormalizedRecord,
    ResolutionStatus,
    ReviewStatus,
    ValidationResult,
)


class ExceptionInvestigator:
    """Assigns structured reason codes and builds actionable human-review items."""

    def investigate(
        self,
        record: NormalizedRecord,
        candidate_pairs: list[CandidatePair],
        validation_failures: list[tuple[CandidatePair, ValidationResult]],
    ) -> Decision:
        reason = self._determine_reason(candidate_pairs, validation_failures)
        rationale = self._build_rationale(reason, candidate_pairs, validation_failures)
        top_conf = max((p.score for p in candidate_pairs), default=0.0)
        val_res = validation_failures[0][1] if validation_failures else None

        return Decision(
            record_id=record.summary_key(),
            status=ResolutionStatus.EXCEPTION,
            stage_resolved=None,
            matched_with_ids=[],
            confidence=round(top_conf, 4),
            rationale=rationale,
            exception_reason=reason,
            validation_result=val_res,
            raw_scores={},
            metadata={},
        )

    @staticmethod
    def _determine_reason(
        candidate_pairs: list[CandidatePair],
        validation_failures: list[tuple[CandidatePair, ValidationResult]],
    ) -> ExceptionReason:
        if validation_failures:
            return ExceptionReason.VALIDATION_FAILED
        if not candidate_pairs:
            return ExceptionReason.NO_CANDIDATE

        scores = [p.score for p in candidate_pairs]
        top_score = max(scores)
        close_scores = [s for s in scores if abs(s - top_score) < 0.10]
        if len(close_scores) >= 2:
            return ExceptionReason.AMBIGUOUS
        return ExceptionReason.LOW_CONFIDENCE

    @staticmethod
    def _build_rationale(
        reason: ExceptionReason,
        candidate_pairs: list[CandidatePair],
        validation_failures: list[tuple[CandidatePair, ValidationResult]],
    ) -> str:
        parts = [f"Exception: {reason.value}."]
        if validation_failures:
            checks = validation_failures[0][1].failed_checks
            parts.append(f"Failed checks: {', '.join(checks)}.")
        if candidate_pairs:
            parts.append(
                f"{len(candidate_pairs)} candidate(s) found, top score={max(p.score for p in candidate_pairs):.2f}."
            )
        return " ".join(parts)

    def package_escalation_queue(
        self,
        exception_decisions: list[Decision],
        records_by_key: dict[str, NormalizedRecord],
        all_candidates: list[CandidatePair] | None = None,
    ) -> list[HumanEscalationItem]:
        all_candidates = all_candidates or []
        queue: list[HumanEscalationItem] = []

        for dec in exception_decisions:
            record = records_by_key.get(dec.record_id)
            closest: list[dict] = []
            related = [
                p
                for p in all_candidates
                if p.record_a.summary_key() == dec.record_id or p.record_b.summary_key() == dec.record_id
            ]
            for p in sorted(related, key=lambda x: -x.score)[:3]:
                other = p.record_b if p.record_a.summary_key() == dec.record_id else p.record_a
                closest.append({
                    "record_id": other.summary_key(),
                    "source": other.source.value,
                    "score": round(p.score, 4),
                    "counterparty": other.counterparty,
                    "amount": str(other.amount),
                    "currency": other.currency,
                    "date": other.date.isoformat(),
                })

            evidence = [dec.rationale]
            if dec.validation_result:
                evidence.extend(dec.validation_result.failed_checks)
            if dec.metadata.get("blocking_miss_reasons"):
                evidence.extend(dec.metadata["blocking_miss_reasons"][:3])

            reason = dec.exception_reason
            severity = self._assign_severity(reason, record.amount if record else Decimal("0.00"))
            queue.append(
                HumanEscalationItem(
                    exception_id=f"EXC-{dec.record_id.replace(':', '-')}",
                    record_id=dec.record_id,
                    source=record.source.value if record else "UNKNOWN",
                    source_record_ids=[dec.record_id],
                    date=record.date.isoformat() if record else "",
                    amount=record.amount if record else Decimal("0.00"),
                    currency=record.currency if record else "USD",
                    counterparty=record.counterparty if record else "",
                    reason_code=reason.value if reason else "UNKNOWN",
                    severity=severity,
                    confidence=dec.confidence,
                    explanation=dec.rationale,
                    evidence=evidence,
                    closest_candidates=closest,
                    failed_validation_checks=dec.validation_result.failed_checks if dec.validation_result else [],
                    suggested_action=self._suggest_action(reason),
                    review_status=ReviewStatus.OPEN,
                    stage=dec.stage_resolved or "EXCEPTION_INVESTIGATION",
                )
            )

        return queue

    @staticmethod
    def _assign_severity(reason: ExceptionReason | None, amount: Decimal) -> str:
        if reason in {ExceptionReason.VALIDATION_FAILED, ExceptionReason.LIKELY_DUPLICATE}:
            return "high"
        if amount >= Decimal("5000.00"):
            return "high"
        if reason in {ExceptionReason.AMBIGUOUS, ExceptionReason.SUPERSEDED}:
            return "medium"
        return "low"

    @staticmethod
    def _suggest_action(reason: ExceptionReason | None) -> str:
        suggestions = {
            ExceptionReason.NO_CANDIDATE: "Search for missing source records or confirm write-off.",
            ExceptionReason.AMBIGUOUS: "Review top competing candidates and manually resolve.",
            ExceptionReason.LOW_CONFIDENCE: "Verify counterparty and amount with vendor.",
            ExceptionReason.LIKELY_DUPLICATE: "Inspect potential duplicate entry and void if confirmed.",
            ExceptionReason.SOURCE_MISSING: "Confirm record exists in upstream source system.",
            ExceptionReason.VALIDATION_FAILED: "Review failed deterministic validation checks and correct source data.",
            ExceptionReason.SUPERSEDED: "Confirm winning match partner and archive losing proposal.",
        }
        return suggestions.get(reason, "Manual finance review required.")
