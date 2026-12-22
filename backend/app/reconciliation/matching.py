"""Multi-signal candidate generation, deterministic exact matching, and RapidFuzz scoring."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from rapidfuzz import fuzz

from app.reconciliation.config import CandidateGenerationConfig, ScoringConfig, get_reconciliation_config
from app.reconciliation.schemas import CandidatePair, FeatureScores, MatchStage, NormalizedRecord


class CandidateGenerator:
    """Multi-signal candidate generation using Reference, Canonical Entity, and Proximity blocking."""

    def __init__(self, config: CandidateGenerationConfig | None = None):
        self.config = config or get_reconciliation_config().candidate_generation
        self.blocking_miss_reasons: dict[str, list[str]] = {}

    def generate(self, records: list[NormalizedRecord]) -> list[CandidatePair]:
        candidates_map: dict[tuple[str, str], CandidatePair] = {}
        self.blocking_miss_reasons = {r.summary_key(): [] for r in records}

        max_date_days = self.config.max_date_diff_days
        max_pct_diff = Decimal(str(self.config.max_amount_pct_diff))
        max_abs_diff = Decimal(str(self.config.max_amount_abs_diff))

        def _consider_pair(r1: NormalizedRecord, r2: NormalizedRecord) -> None:
            if r1.source == r2.source:
                return
            if r1.currency != r2.currency:
                msg_a = f"Currency mismatch ({r1.currency} vs {r2.currency}) with {r2.summary_key()}"
                if msg_a not in self.blocking_miss_reasons[r1.summary_key()]:
                    self.blocking_miss_reasons[r1.summary_key()].append(msg_a)
                msg_b = f"Currency mismatch ({r2.currency} vs {r1.currency}) with {r1.summary_key()}"
                if msg_b not in self.blocking_miss_reasons[r2.summary_key()]:
                    self.blocking_miss_reasons[r2.summary_key()].append(msg_b)
                return

            pair_key = tuple(sorted([r1.summary_key(), r2.summary_key()]))
            amount_diff = abs(r1.amount - r2.amount)
            max_amount = max(abs(r1.amount), abs(r2.amount))
            pct_diff = (amount_diff / max_amount) if max_amount > Decimal("0.00") else Decimal("0.00")
            date_diff = abs((r1.date - r2.date).days)

            matched_signals: list[str] = []

            ref1 = (r1.reference_id or "").strip().upper()
            ref2 = (r2.reference_id or "").strip().upper()
            if self.config.enable_reference_blocking and ref1 and ref2:
                if ref1 == ref2 or (len(ref1) >= 6 and (ref1 in ref2 or ref2 in ref1)):
                    matched_signals.append("reference_match")

            if (
                self.config.enable_entity_blocking
                and r1.canonical_entity
                and r2.canonical_entity
                and r1.canonical_entity == r2.canonical_entity
                and date_diff <= max_date_days * 3
            ):
                matched_signals.append("canonical_entity_match")

            within_amount = (pct_diff <= max_pct_diff) or (amount_diff <= max_abs_diff)
            within_date = date_diff <= max_date_days
            if self.config.enable_proximity_blocking and within_amount and within_date:
                matched_signals.append("proximity_window")

            if matched_signals:
                if pair_key not in candidates_map:
                    candidates_map[pair_key] = CandidatePair(
                        record_a=r1,
                        record_b=r2,
                        score=0.0,
                        feature_scores=FeatureScores(
                            name_similarity=0.0,
                            amount_proximity=max(0.0, float(Decimal("1.0") - pct_diff)),
                            date_proximity=max(0.0, 1.0 - (date_diff / 14.0)),
                            composite_score=0.0,
                            amount_diff=amount_diff,
                            date_diff_days=date_diff,
                        ),
                        matched_on=matched_signals,
                        stage=MatchStage.FUZZY_DIRECT,
                        metadata={"blocking_signals": matched_signals},
                    )
                else:
                    existing = candidates_map[pair_key]
                    for sig in matched_signals:
                        if sig not in existing.matched_on:
                            existing.matched_on.append(sig)
            else:
                if not within_date:
                    self.blocking_miss_reasons[r1.summary_key()].append(
                        f"Date lag {date_diff}d with {r2.summary_key()}"
                    )
                    self.blocking_miss_reasons[r2.summary_key()].append(
                        f"Date lag {date_diff}d with {r1.summary_key()}"
                    )
                if not within_amount:
                    self.blocking_miss_reasons[r1.summary_key()].append(
                        f"Amount diff {amount_diff:.2f} ({float(pct_diff):.1%}) with {r2.summary_key()}"
                    )
                    self.blocking_miss_reasons[r2.summary_key()].append(
                        f"Amount diff {amount_diff:.2f} ({float(pct_diff):.1%}) with {r1.summary_key()}"
                    )

        # Indexed Blocking 1: Reference ID buckets
        if self.config.enable_reference_blocking:
            ref_buckets: dict[str, list[NormalizedRecord]] = defaultdict(list)
            for r in records:
                ref = (r.reference_id or "").strip().upper()
                if ref:
                    ref_buckets[ref].append(r)
            for bucket in ref_buckets.values():
                for i in range(len(bucket)):
                    for j in range(i + 1, len(bucket)):
                        _consider_pair(bucket[i], bucket[j])

        # Indexed Blocking 2: Canonical Entity buckets
        if self.config.enable_entity_blocking:
            entity_buckets: dict[str, list[NormalizedRecord]] = defaultdict(list)
            for r in records:
                if r.canonical_entity:
                    entity_buckets[r.canonical_entity].append(r)
            for bucket in entity_buckets.values():
                for i in range(len(bucket)):
                    for j in range(i + 1, len(bucket)):
                        _consider_pair(bucket[i], bucket[j])

        # Indexed Blocking 3: Date-sorted sliding window per currency (avoids O(n^2) on large datasets)
        if self.config.enable_proximity_blocking:
            by_date = sorted(records, key=lambda r: r.date)
            for i in range(len(by_date)):
                r1 = by_date[i]
                for j in range(i + 1, len(by_date)):
                    r2 = by_date[j]
                    if (r2.date - r1.date).days > max_date_days:
                        break
                    _consider_pair(r1, r2)

        return list(candidates_map.values())

    def get_miss_reasons(self, record_key: str) -> list[str]:
        return self.blocking_miss_reasons.get(record_key, [])


class ExactMatcher:
    """Deterministic exact matcher across cross-source records (no LLM involvement)."""

    def match(self, records: list[NormalizedRecord]) -> tuple[list[CandidatePair], list[NormalizedRecord]]:
        buckets: dict[str, list[NormalizedRecord]] = defaultdict(list)
        for r in records:
            key = f"{r.date.isoformat()}|{r.amount:.2f}|{r.currency}"
            buckets[key].append(r)

        candidates: list[CandidatePair] = []
        matched_keys: set[str] = set()

        for bucket_records in buckets.values():
            if len(bucket_records) < 2:
                continue
            for i in range(len(bucket_records)):
                for j in range(i + 1, len(bucket_records)):
                    r1 = bucket_records[i]
                    r2 = bucket_records[j]
                    if r1.source == r2.source:
                        continue
                    same_name = bool(r1.counterparty and r1.counterparty == r2.counterparty)
                    same_entity = bool(r1.canonical_entity and r1.canonical_entity == r2.canonical_entity)
                    if not (same_name or same_entity):
                        continue
                    if r1.summary_key() in matched_keys or r2.summary_key() in matched_keys:
                        continue

                    candidates.append(
                        CandidatePair(
                            record_a=r1,
                            record_b=r2,
                            score=1.0,
                            feature_scores=FeatureScores(
                                name_similarity=1.0,
                                amount_proximity=1.0,
                                date_proximity=1.0,
                                composite_score=1.0,
                                amount_diff=Decimal("0.00"),
                                date_diff_days=0,
                            ),
                            matched_on=["date", "amount", "currency", "counterparty" if same_name else "canonical_entity"],
                            stage=MatchStage.EXACT,
                            metadata={},
                        )
                    )
                    matched_keys.add(r1.summary_key())
                    matched_keys.add(r2.summary_key())

        unmatched = [r for r in records if r.summary_key() not in matched_keys]
        return candidates, unmatched


class FuzzyScorer:
    """RapidFuzz-based multi-signal scorer with configurable weights."""

    def __init__(self, scoring_config: ScoringConfig | None = None):
        self.config = scoring_config or get_reconciliation_config().scoring

    def score_candidates(self, candidates: list[CandidatePair]) -> list[CandidatePair]:
        total_w = self.config.weight_name + self.config.weight_amount + self.config.weight_date
        w_name = self.config.weight_name / total_w
        w_amount = self.config.weight_amount / total_w
        w_date = self.config.weight_date / total_w

        scored: list[CandidatePair] = []
        for pair in candidates:
            r1 = pair.record_a
            r2 = pair.record_b

            name_sim = fuzz.token_sort_ratio(r1.counterparty or "", r2.counterparty or "") / 100.0
            if r1.canonical_entity and r2.canonical_entity and r1.canonical_entity == r2.canonical_entity:
                name_sim = max(name_sim, 0.90)

            max_amount = max(r1.amount, r2.amount)
            if max_amount > Decimal("0.00"):
                amount_prox = max(0.0, float(Decimal("1.0") - (pair.feature_scores.amount_diff / max_amount)))
            else:
                amount_prox = 1.0

            date_prox = max(0.0, 1.0 - (pair.feature_scores.date_diff_days / 14.0))
            composite = (name_sim * w_name) + (amount_prox * w_amount) + (date_prox * w_date)

            pair.feature_scores.name_similarity = round(name_sim, 4)
            pair.feature_scores.amount_proximity = round(amount_prox, 4)
            pair.feature_scores.date_proximity = round(date_prox, 4)
            pair.feature_scores.composite_score = round(composite, 4)
            pair.score = round(composite, 4)
            scored.append(pair)

        scored.sort(key=lambda p: p.score, reverse=True)
        return scored
