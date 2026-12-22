"""Ground-truth evaluation framework for the FinVoice Reconciliation Engine."""

from __future__ import annotations

from app.reconciliation.schemas import (
    EvaluationMetrics,
    GroundTruthStore,
    PipelineResult,
    ResolutionStatus,
)


class ReconciliationEvaluator:
    """Computes precision, recall, F1, candidate recall, AI stats, financial safety, and canonical metrics."""

    def __init__(self, gt_store: GroundTruthStore):
        self.gt_store = gt_store

    def evaluate_pipeline_result(self, result: PipelineResult, is_synthetic: bool = True) -> EvaluationMetrics:
        records = result.records
        decisions = result.decisions
        amount_by_key = {r.summary_key(): float(r.amount) for r in records}

        gt_pairs = self.gt_store.get_all_ground_truth_pairs()
        total_gt_pairs = len(gt_pairs)

        true_positives = 0
        false_positives = 0
        resolved_count = 0
        exception_count = 0
        exceptions_by_reason: dict[str, int] = {}
        seen_pairs: set[tuple[str, str]] = set()

        auto_tp = 0
        auto_pairs = 0
        exact_tp = 0
        fuzzy_tp = 0
        ai_committed_tp = 0
        ai_committed_pairs = 0

        matched_value = 0.0
        exception_value = 0.0
        incorrectly_matched_value = 0.0
        decided_record_ids: set[str] = set()
        commit_counts: dict[str, int] = {}

        for d in decisions:
            decided_record_ids.add(d.record_id)
            amt = amount_by_key.get(d.record_id, 0.0)

            if d.status == ResolutionStatus.RESOLVED:
                resolved_count += 1
                matched_value += amt
                commit_counts[d.record_id] = commit_counts.get(d.record_id, 0) + 1
                for r2_key in d.matched_with_ids:
                    pair_key = tuple(sorted([d.record_id, r2_key]))
                    if pair_key in seen_pairs:
                        continue
                    seen_pairs.add(pair_key)
                    src_a, id_a = d.record_id.split(":", 1)
                    src_b, id_b = r2_key.split(":", 1)
                    is_tp = self.gt_store.is_true_match(src_a, id_a, src_b, id_b)
                    if is_tp:
                        true_positives += 1
                    else:
                        false_positives += 1
                        incorrectly_matched_value += amt

                    stage = d.stage_resolved or ""
                    if stage == "EXACT":
                        auto_pairs += 1
                        if is_tp:
                            exact_tp += 1
                            auto_tp += 1
                    elif stage == "FUZZY_DIRECT":
                        auto_pairs += 1
                        if is_tp:
                            fuzzy_tp += 1
                            auto_tp += 1
                    elif stage == "AI_VERIFIED":
                        ai_committed_pairs += 1
                        if is_tp:
                            ai_committed_tp += 1
            elif d.status == ResolutionStatus.EXCEPTION:
                exception_count += 1
                exception_value += amt
                reason = d.exception_reason.value if d.exception_reason else "UNKNOWN"
                exceptions_by_reason[reason] = exceptions_by_reason.get(reason, 0) + 1

        false_negatives = max(0, total_gt_pairs - true_positives)
        precision = true_positives / (true_positives + false_positives) if (true_positives + false_positives) > 0 else 0.0
        recall = true_positives / total_gt_pairs if total_gt_pairs > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

        raw_cand_set = {tuple(sorted(p)) for p in result.raw_candidate_pair_keys}
        raw_cand_tp = len(gt_pairs.intersection(raw_cand_set))
        raw_candidate_recall = raw_cand_tp / total_gt_pairs if total_gt_pairs > 0 else 0.0

        exact_set = {tuple(sorted(p)) for p in result.exact_match_pair_keys}
        exact_cov = len(gt_pairs.intersection(exact_set)) / total_gt_pairs if total_gt_pairs > 0 else 0.0

        total_records = len(records)
        total_value = sum(float(r.amount) for r in records)
        silent_drop_count = len({r.summary_key() for r in records} - decided_record_ids)
        dup_escapes = sum(1 for c in commit_counts.values() if c > 1)
        duplicate_escape_rate = dup_escapes / total_records if total_records > 0 else 0.0
        proposed_count = len(seen_pairs) + len(result.validation_failure_details)
        critical_error_rate = result.critical_error_count / proposed_count if proposed_count > 0 else 0.0

        acct = result.accounting_summary
        throughput = (total_records / (result.processing_time_ms / 1000.0)) if result.processing_time_ms > 0 else 0.0

        return EvaluationMetrics(
            total_records=total_records,
            total_ground_truth_pairs=total_gt_pairs,
            proposed_pairs_count=len(seen_pairs),
            true_positives=true_positives,
            false_positives=false_positives,
            false_negatives=false_negatives,
            precision=round(precision, 4),
            recall=round(recall, 4),
            f1_score=round(f1, 4),
            raw_candidate_recall=round(raw_candidate_recall, 4),
            exact_match_coverage=round(exact_cov, 4),
            fuzzy_resolution_coverage=round(fuzzy_tp / total_gt_pairs, 4) if total_gt_pairs > 0 else 0.0,
            ai_resolution_coverage=round(ai_committed_tp / total_gt_pairs, 4) if total_gt_pairs > 0 else 0.0,
            final_reconciliation_recall=round(recall, 4),
            candidate_recall=round(raw_candidate_recall, 4),
            false_match_rate=round(1.0 - precision, 4) if (true_positives + false_positives) > 0 else 0.0,
            match_rate=round(resolved_count / total_records, 4) if total_records > 0 else 0.0,
            exact_matches_count=result.exact_match_count,
            fuzzy_matches_count=result.fuzzy_match_count,
            auto_resolution_rate=round((result.exact_match_count + result.fuzzy_match_count) / total_records, 4) if total_records > 0 else 0.0,
            auto_resolution_precision=round(auto_tp / auto_pairs, 4) if auto_pairs > 0 else 0.0,
            auto_resolution_recall=round(auto_tp / total_gt_pairs, 4) if total_gt_pairs > 0 else 0.0,
            ai_matches_count=result.ai_match_count,
            ai_invocations_count=result.ai_invocations,
            ai_accepted_count=result.ai_accepted,
            ai_rejected_count=result.ai_rejected,
            ai_validation_failed_count=result.ai_validation_failed_count,
            ai_superseded_count=result.ai_superseded_count,
            ai_failed_count=result.ai_failed_count,
            ai_committed_count=ai_committed_pairs,
            ai_provider_mode=result.ai_provider_mode,
            ai_model=result.ai_model_used,
            ai_latency_ms=result.ai_total_latency_ms,
            ai_estimated_cost_usd=result.ai_estimated_cost_usd,
            ai_usage_rate=round(result.ai_invocations / total_records, 4) if total_records > 0 else 0.0,
            ai_acceptance_rate=round(result.ai_accepted / result.ai_invocations, 4) if result.ai_invocations > 0 else 0.0,
            ai_commitment_rate=round(ai_committed_pairs / result.ai_accepted, 4) if result.ai_accepted > 0 else 0.0,
            ai_supersession_rate=round(result.ai_superseded_count / result.ai_accepted, 4) if result.ai_accepted > 0 else 0.0,
            ai_validation_failure_rate=round(result.ai_validation_failed_count / result.ai_accepted, 4) if result.ai_accepted > 0 else 0.0,
            ai_recommendation_precision=round(ai_committed_tp / ai_committed_pairs, 4) if ai_committed_pairs > 0 else 0.0,
            ai_precision=round(ai_committed_tp / ai_committed_pairs, 4) if ai_committed_pairs > 0 else 0.0,
            ai_recall=round(ai_committed_tp / total_gt_pairs, 4) if total_gt_pairs > 0 else 0.0,
            automation_rate=round(resolved_count / total_records, 4) if total_records > 0 else 0.0,
            exceptions_count=exception_count,
            superseded_count=len(result.superseded_decisions),
            validation_failed_count=len(result.validation_failure_details),
            exceptions_by_reason=exceptions_by_reason,
            total_value=round(total_value, 2),
            matched_value=round(matched_value, 2),
            exception_value=round(exception_value, 2),
            incorrectly_matched_value=round(incorrectly_matched_value, 2),
            value_reconciliation_rate=round(matched_value / total_value, 4) if total_value > 0 else 0.0,
            canonical_transactions=acct.canonical_transactions if acct else 0,
            fully_reconciled_transactions=acct.fully_reconciled_transactions if acct else 0,
            partially_reconciled_transactions=acct.partially_reconciled_transactions if acct else 0,
            unresolved_transactions=acct.unresolved_transactions if acct else 0,
            total_canonical_value=float(acct.total_canonical_value) if acct else 0.0,
            matched_canonical_value=float(acct.matched_canonical_value) if acct else 0.0,
            unresolved_canonical_value=float(acct.unresolved_canonical_value) if acct else 0.0,
            duplicate_value=float(acct.duplicate_value) if acct else 0.0,
            duplicate_escape_rate=round(duplicate_escape_rate, 4),
            critical_error_rate=round(critical_error_rate, 4),
            silent_drop_count=silent_drop_count,
            processing_time_ms=result.processing_time_ms,
            throughput_records_per_sec=round(throughput, 2),
            is_synthetic_benchmark=is_synthetic,
        )
