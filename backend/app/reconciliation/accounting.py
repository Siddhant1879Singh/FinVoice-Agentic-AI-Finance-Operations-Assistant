"""Canonical financial accounting — groups linked source records to prevent double-counting.

If one transaction appears in Ledger ($1,000), Bank ($1,000), and Invoice ($1,000),
this module produces ONE CanonicalTransactionGroup with canonical_amount=$1,000
while preserving all three source record references.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import uuid

from app.reconciliation.schemas import (
    CanonicalAccountingSummary,
    CanonicalTransactionGroup,
    Decision,
    ExceptionReason,
    NormalizedRecord,
    ResolutionStatus,
    SourceType,
)


class CanonicalAccountant:
    """Builds canonical transaction groups and de-duplicated financial aggregations."""

    @staticmethod
    def build_canonical_accounting(
        records: list[NormalizedRecord],
        decisions: list[Decision],
        duplicate_map: dict[str, str] | None = None,
    ) -> tuple[list[CanonicalTransactionGroup], CanonicalAccountingSummary]:
        duplicate_map = duplicate_map or {}
        records_by_key = {r.summary_key(): r for r in records}
        decisions_by_key: dict[str, Decision] = {}
        for d in decisions:
            if d.status != ResolutionStatus.SUPERSEDED:
                decisions_by_key[d.record_id] = d

        # Union-Find over resolved match relationships
        parent: dict[str, str] = {r.summary_key(): r.summary_key() for r in records}

        def find(x: str) -> str:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: str, b: str) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        for d in decisions:
            if d.status == ResolutionStatus.RESOLVED and d.record_id in parent:
                for partner in d.matched_with_ids:
                    if partner in parent:
                        union(d.record_id, partner)

        components: dict[str, list[NormalizedRecord]] = defaultdict(list)
        for r in records:
            components[find(r.summary_key())].append(r)

        groups: list[CanonicalTransactionGroup] = []
        source_val_by_cur: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
        canon_val_by_cur: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
        matched_val_by_cur: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
        unresolved_val_by_cur: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
        dup_val_by_cur: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
        exc_val_by_cur: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))

        for r in records:
            source_val_by_cur[r.currency] += r.amount

        fully_count = 0
        partial_count = 0
        unresolved_count = 0

        for idx, (_root, comp_records) in enumerate(sorted(components.items(), key=lambda kv: kv[0]), start=1):
            # Pick representative record: prefer LEDGER -> INVOICE -> BANK
            priority = {SourceType.LEDGER: 0, SourceType.INVOICE: 1, SourceType.BANK: 2}
            ordered = sorted(comp_records, key=lambda r: (priority.get(r.source, 9), r.id))
            rep = ordered[0]

            ledger_ids = [r.id for r in comp_records if r.source == SourceType.LEDGER]
            bank_ids = [r.id for r in comp_records if r.source == SourceType.BANK]
            invoice_ids = [r.id for r in comp_records if r.source == SourceType.INVOICE]
            distinct_sources = {r.source for r in comp_records}

            is_dup = any(r.summary_key() in duplicate_map for r in comp_records)
            comp_decs = [decisions_by_key.get(r.summary_key()) for r in comp_records]
            resolved_decs = [d for d in comp_decs if d and d.status == ResolutionStatus.RESOLVED]
            exc_decs = [d for d in comp_decs if d and d.status == ResolutionStatus.EXCEPTION]

            if len(distinct_sources) >= 3 and len(resolved_decs) >= 2:
                rec_status = "FULLY_RECONCILED"
                fully_count += 1
            elif len(distinct_sources) >= 2 and resolved_decs:
                rec_status = "PARTIALLY_RECONCILED"
                partial_count += 1
            else:
                rec_status = "UNRESOLVED"
                unresolved_count += 1

            stage = (
                resolved_decs[0].stage_resolved
                if resolved_decs and resolved_decs[0].stage_resolved
                else "UNMATCHED"
            )
            conf = max((d.confidence for d in resolved_decs), default=0.0)
            exc_reason = (
                exc_decs[0].exception_reason.value
                if exc_decs and exc_decs[0].exception_reason
                else None
            )

            canon_amt = rep.amount.quantize(Decimal("0.01"))
            cur = rep.currency

            if is_dup:
                dup_val_by_cur[cur] += canon_amt
            else:
                canon_val_by_cur[cur] += canon_amt
                if rec_status in {"FULLY_RECONCILED", "PARTIALLY_RECONCILED"}:
                    matched_val_by_cur[cur] += canon_amt
                else:
                    unresolved_val_by_cur[cur] += canon_amt

            if exc_decs:
                for r in comp_records:
                    d = decisions_by_key.get(r.summary_key())
                    if d and d.status == ResolutionStatus.EXCEPTION and d.exception_reason != ExceptionReason.LIKELY_DUPLICATE:
                        exc_val_by_cur[r.currency] += r.amount

            groups.append(
                CanonicalTransactionGroup(
                    canonical_id=f"CTX-{idx:04d}-{uuid.uuid5(uuid.NAMESPACE_DNS, rep.summary_key()).hex[:6].upper()}",
                    counterparty=rep.counterparty,
                    canonical_entity=rep.canonical_entity,
                    transaction_date=rep.date,
                    canonical_amount=canon_amt,
                    currency=cur,
                    source_record_keys=[r.summary_key() for r in ordered],
                    ledger_record_ids=ledger_ids,
                    bank_record_ids=bank_ids,
                    invoice_record_ids=invoice_ids,
                    reconciliation_status=rec_status,
                    match_stage=stage,
                    confidence=round(conf, 4),
                    validation_passed=all(
                        d.validation_result.is_valid
                        for d in resolved_decs
                        if d.validation_result is not None
                    ),
                    is_duplicate=is_dup,
                    exception_reason=exc_reason,
                )
            )

        q = lambda d: {k: v.quantize(Decimal("0.01")) for k, v in sorted(d.items())}
        sum_vals = lambda d: sum(d.values(), Decimal("0.00")).quantize(Decimal("0.01"))

        summary = CanonicalAccountingSummary(
            total_source_records=len(records),
            canonical_transactions=len(groups),
            fully_reconciled_transactions=fully_count,
            partially_reconciled_transactions=partial_count,
            unresolved_transactions=unresolved_count,
            source_record_value_by_currency=q(source_val_by_cur),
            canonical_value_by_currency=q(canon_val_by_cur),
            matched_canonical_value_by_currency=q(matched_val_by_cur),
            unresolved_canonical_value_by_currency=q(unresolved_val_by_cur),
            duplicate_value_by_currency=q(dup_val_by_cur),
            exception_value_by_currency=q(exc_val_by_cur),
            total_source_value=sum_vals(source_val_by_cur),
            total_canonical_value=sum_vals(canon_val_by_cur),
            matched_canonical_value=sum_vals(matched_val_by_cur),
            unresolved_canonical_value=sum_vals(unresolved_val_by_cur),
            duplicate_value=sum_vals(dup_val_by_cur),
            exception_value=sum_vals(exc_val_by_cur),
        )
        return groups, summary
