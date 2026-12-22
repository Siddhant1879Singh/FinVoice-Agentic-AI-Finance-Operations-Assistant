"""Deterministic financial validator using Decimal arithmetic for all monetary checks."""

from __future__ import annotations

from decimal import Decimal

from app.reconciliation.config import ValidatorConfig, get_reconciliation_config
from app.reconciliation.schemas import CandidatePair, ValidationResult


class DeterministicValidator:
    """Authoritative deterministic gatekeeper: AI recommendations can never override failed checks."""

    def __init__(
        self,
        max_amount_abs: Decimal | float | None = None,
        max_amount_pct: Decimal | float | None = None,
        max_date_days: int | None = None,
        config: ValidatorConfig | None = None,
    ):
        cfg = config or get_reconciliation_config().validator
        self.max_amount_abs = Decimal(str(max_amount_abs if max_amount_abs is not None else cfg.max_amount_abs_tolerance))
        self.max_amount_pct = Decimal(str(max_amount_pct if max_amount_pct is not None else cfg.max_amount_pct_tolerance))
        self.max_date_days = max_date_days if max_date_days is not None else cfg.max_date_tolerance_days

    def validate(
        self,
        pair: CandidatePair,
        committed_keys: set[str],
        duplicate_map: dict[str, str] | None = None,
    ) -> ValidationResult:
        r1 = pair.record_a
        r2 = pair.record_b

        failed_checks: list[str] = []
        notes: list[str] = []

        # 1. Duplicate-commit check
        if r1.summary_key() in committed_keys:
            failed_checks.append(f"{r1.summary_key()} already committed")
        if r2.summary_key() in committed_keys:
            failed_checks.append(f"{r2.summary_key()} already committed")

        # 2. Intra-source duplicate clone check
        if duplicate_map:
            if r1.summary_key() in duplicate_map:
                failed_checks.append(
                    f"Intra-source duplicate: {r1.summary_key()} is a duplicate clone of {duplicate_map[r1.summary_key()]}"
                )
            if r2.summary_key() in duplicate_map:
                failed_checks.append(
                    f"Intra-source duplicate: {r2.summary_key()} is a duplicate clone of {duplicate_map[r2.summary_key()]}"
                )

        # 3. Currency consistency
        if r1.currency != r2.currency:
            failed_checks.append(f"Currency mismatch: {r1.currency} vs {r2.currency}")

        # 4. Sign / negative amount guard (credit notes vs debits must not silently collapse)
        if (r1.amount < Decimal("0.00")) != (r2.amount < Decimal("0.00")):
            failed_checks.append(
                f"Sign mismatch: {r1.currency} {r1.amount:.2f} vs {r2.currency} {r2.amount:.2f}"
            )

        # 5. Amount tolerance (strict Decimal arithmetic; BOTH absolute AND percentage checked independently)
        amount_diff = abs(r1.amount - r2.amount).quantize(Decimal("0.01"))
        max_amount = max(abs(r1.amount), abs(r2.amount))
        if max_amount == Decimal("0.00"):
            pct_diff = Decimal("0.00")
        elif min(abs(r1.amount), abs(r2.amount)) == Decimal("0.00"):
            pct_diff = Decimal("1.00")
        else:
            pct_diff = amount_diff / max_amount

        amount_failed = False
        if amount_diff > self.max_amount_abs:
            failed_checks.append(
                f"Amount diff {r1.currency} {amount_diff:.2f} exceeds abs tolerance {self.max_amount_abs:.2f}"
            )
            amount_failed = True
        if pct_diff > self.max_amount_pct:
            failed_checks.append(
                f"Amount diff {float(pct_diff):.2%} exceeds pct tolerance {float(self.max_amount_pct):.2%}"
            )
            amount_failed = True
        if not amount_failed:
            notes.append(f"Amount diff {r1.currency} {amount_diff:.2f} ({float(pct_diff):.2%}) within tolerance")

        # 6. Date tolerance
        date_diff = abs((r1.date - r2.date).days)
        if date_diff > self.max_date_days:
            failed_checks.append(
                f"Date diff {date_diff} days exceeds tolerance {self.max_date_days} days"
            )
        else:
            notes.append(f"Date diff {date_diff} days within tolerance")

        # 7. Same-source guard
        if r1.source == r2.source:
            failed_checks.append(f"Same source: both from {r1.source.value}")

        return ValidationResult(
            is_valid=len(failed_checks) == 0,
            failed_checks=failed_checks,
            notes=notes,
            details={
                "amount_diff": str(amount_diff),
                "amount_pct_diff": round(float(pct_diff), 4),
                "date_diff_days": date_diff,
            },
        )
