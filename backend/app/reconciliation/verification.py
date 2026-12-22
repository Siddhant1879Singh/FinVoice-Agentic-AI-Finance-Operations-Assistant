"""Structured AI verification for mid-band reconciliation candidates.

AI is strictly advisory: it never independently commits financial matches,
never overrides deterministic validation, and never silently replaces a failed
live provider call with a mock success.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal
import time

from pydantic import BaseModel, Field
from rapidfuzz import fuzz

from app.agents.llm_provider import get_llm_service
from app.reconciliation.config import AIVerificationConfig, get_reconciliation_config
from app.reconciliation.normalization import CANONICAL_ENTITY_CATALOG
from app.reconciliation.schemas import CandidatePair, MatchStage


class AIVerificationResponse(BaseModel):
    decision: str = Field(description="Either 'MATCH' or 'NO_MATCH'")
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str
    evidence: list[str] = Field(default_factory=list)
    entity_match: bool = False
    amount_assessment: str = "AGREES"
    date_assessment: str = "PLAUSIBLE"
    risk_flags: list[str] = Field(default_factory=list)
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    model_used: str = "mock-deterministic-v1"
    provider_mode: str = "MOCK"
    is_error: bool = False


class _StructuredLLMPayload(BaseModel):
    decision: str = Field(description="'MATCH' or 'NO_MATCH'")
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str
    evidence: list[str] = Field(default_factory=list)
    entity_match: bool = False
    amount_assessment: str = "AGREES"
    date_assessment: str = "PLAUSIBLE"
    risk_flags: list[str] = Field(default_factory=list)


class AIVerificationResult(BaseModel):
    is_match: bool
    confidence: float
    reasoning: str
    evidence: list[str] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    model_used: str = ""
    provider_mode: str = "MOCK"
    is_error: bool = False


class BaseReconciliationVerifier(ABC):
    provider_mode: str = "MOCK"

    @abstractmethod
    def verify(self, pair: CandidatePair) -> AIVerificationResponse:
        ...


class MockReconciliationVerifier(BaseReconciliationVerifier):
    """Explicitly configured deterministic verifier for offline tests and reproducible benchmarks."""

    provider_mode = "MOCK"

    def __init__(self, acceptance_threshold: float = 0.75):
        self.acceptance_threshold = acceptance_threshold

    def verify(self, pair: CandidatePair) -> AIVerificationResponse:
        t0 = time.perf_counter()
        r1 = pair.record_a
        r2 = pair.record_b
        name_a = (r1.counterparty or "").strip().upper()
        name_b = (r2.counterparty or "").strip().upper()

        evidence: list[str] = []
        risk_flags: list[str] = []

        canon_a = r1.canonical_entity or self._resolve_alias(name_a)
        canon_b = r2.canonical_entity or self._resolve_alias(name_b)

        entity_match = False
        confidence = 0.0

        if canon_a and canon_b and canon_a == canon_b:
            entity_match = True
            confidence = 0.92
            evidence.append(f"Counterparties map to canonical entity '{canon_a}'.")
        elif canon_a and canon_b and canon_a != canon_b:
            entity_match = False
            confidence = 0.15
            risk_flags.append(f"Conflicting canonical entities: '{canon_a}' vs '{canon_b}'.")
            evidence.append("Explicit cross-entity mismatch detected.")
        else:
            clean_a = name_a.replace("*", " ")
            clean_b = name_b.replace("*", " ")
            if clean_a and clean_b and (clean_a in clean_b or clean_b in clean_a):
                entity_match = True
                confidence = 0.88
                evidence.append("Counterparty substring containment match.")
            else:
                sim = fuzz.token_sort_ratio(clean_a, clean_b) / 100.0
                if sim >= 0.80:
                    entity_match = True
                    confidence = 0.60 + sim * 0.30
                    evidence.append(f"High token similarity: {sim:.2f}")
                elif sim >= 0.55:
                    confidence = 0.40 + sim * 0.25
                    evidence.append(f"Moderate token similarity: {sim:.2f}")
                else:
                    confidence = sim * 0.40
                    risk_flags.append(f"Low name similarity: {sim:.2f}")

        if r1.reference_id and r2.reference_id and r1.reference_id == r2.reference_id:
            confidence = min(0.98, max(confidence, 0.88))
            evidence.append(f"Shared reference identifier '{r1.reference_id}'.")

        amount_diff = pair.feature_scores.amount_diff
        max_amount = max(r1.amount, r2.amount)
        pct_diff = (amount_diff / max_amount) if max_amount > Decimal("0.00") else Decimal("0.00")

        if amount_diff == Decimal("0.00"):
            amount_assessment = "EXACT_PARITY"
            evidence.append("Exact amount parity.")
        elif amount_diff <= Decimal("28.00") or pct_diff <= Decimal("0.05"):
            amount_assessment = "WITHIN_FEE_TOLERANCE"
            evidence.append(f"Minor amount variance ({r1.currency} {amount_diff:.2f}, {float(pct_diff):.1%}).")
        else:
            amount_assessment = "DISCREPANT"
            risk_flags.append(f"Significant amount variance: {r1.currency} {amount_diff:.2f} ({float(pct_diff):.1%}).")
            confidence = max(0.0, confidence - 0.25)

        date_diff = pair.feature_scores.date_diff_days
        if date_diff == 0:
            date_assessment = "SAME_DAY"
            evidence.append("Same-day settlement.")
        elif date_diff <= 5:
            date_assessment = "PLAUSIBLE_TIMING_LAG"
            evidence.append(f"Plausible settlement lag ({date_diff} days).")
        elif date_diff <= 10:
            date_assessment = "EXTENDED_LAG"
            evidence.append(f"Extended settlement lag ({date_diff} days).")
        else:
            date_assessment = "OUT_OF_WINDOW"
            risk_flags.append(f"Date lag exceeds standard window ({date_diff} days).")
            confidence = max(0.0, confidence - 0.20)

        is_match = confidence >= self.acceptance_threshold and len(risk_flags) == 0
        decision = "MATCH" if is_match else "NO_MATCH"
        rationale = f"Mock AI verification judged {decision} (confidence {confidence:.2f}). Evidence: {'; '.join(evidence)}"
        if risk_flags:
            rationale += f" Risks: {'; '.join(risk_flags)}"

        latency_ms = max(0.5, (time.perf_counter() - t0) * 1000.0)
        return AIVerificationResponse(
            decision=decision,
            confidence=round(confidence, 4),
            rationale=rationale,
            evidence=evidence,
            entity_match=entity_match,
            amount_assessment=amount_assessment,
            date_assessment=date_assessment,
            risk_flags=risk_flags,
            latency_ms=round(latency_ms, 2),
            cost_usd=0.0,
            model_used="mock-deterministic-v1",
            provider_mode="MOCK",
            is_error=False,
        )

    @staticmethod
    def _resolve_alias(name: str) -> str | None:
        clean = name.replace("*", " ").upper()
        for canonical, aliases in CANONICAL_ENTITY_CATALOG.items():
            for alias in [canonical, *aliases]:
                au = alias.upper()
                if au == clean or (len(au) >= 4 and (au in clean or clean in au)):
                    return canonical
        return None


class LiveReconciliationVerifier(BaseReconciliationVerifier):
    """Live LLM verifier backed by FinVoice's centralized LLMProviderService.

    Never silently falls back to mock success when a live provider fails or is unconfigured.
    """

    provider_mode = "LIVE"

    def __init__(self, model_override: str | None = None):
        self.model_override = model_override
        self.llm_service = get_llm_service()

    def verify(self, pair: CandidatePair) -> AIVerificationResponse:
        info = self.llm_service.active_provider_info()
        if info["active_provider"] == "local_fallback":
            return AIVerificationResponse(
                decision="NO_MATCH",
                confidence=0.0,
                rationale="Live AI verification requested, but no OpenAI or Gemini API key is configured.",
                evidence=[],
                risk_flags=["LIVE_PROVIDER_UNCONFIGURED"],
                latency_ms=0.0,
                cost_usd=0.0,
                model_used="unconfigured",
                provider_mode="LIVE_ERROR",
                is_error=True,
            )

        r1, r2 = pair.record_a, pair.record_b
        system_prompt = (
            "You are a senior financial reconciliation controller. Evaluate whether two records "
            "from different accounting systems represent the same underlying business transaction. "
            "Return structured JSON with decision ('MATCH' or 'NO_MATCH'), confidence (0.0-1.0), "
            "rationale, evidence, entity_match, amount_assessment, date_assessment, and risk_flags."
        )
        user_prompt = (
            f"Record A ({r1.source.value}): id={r1.id}, date={r1.date.isoformat()}, "
            f"amount={r1.currency} {r1.amount:.2f}, counterparty='{r1.counterparty}', "
            f"canonical='{r1.canonical_entity}', reference='{r1.reference_id}'\n"
            f"Record B ({r2.source.value}): id={r2.id}, date={r2.date.isoformat()}, "
            f"amount={r2.currency} {r2.amount:.2f}, counterparty='{r2.counterparty}', "
            f"canonical='{r2.canonical_entity}', reference='{r2.reference_id}'\n"
            f"Amount diff: {pair.feature_scores.amount_diff:.2f}, Date diff: {pair.feature_scores.date_diff_days} days, "
            f"Fuzzy score: {pair.score:.4f}."
        )

        res = self.llm_service.invoke_structured(
            system_prompt,
            user_prompt,
            _StructuredLLMPayload,
            fallback_obj=None,
            model_override=self.model_override,
        )
        if not res.used_live_llm or res.parsed is None:
            return AIVerificationResponse(
                decision="NO_MATCH",
                confidence=0.0,
                rationale="Live AI verification call failed; refusing to substitute mock match.",
                evidence=[],
                risk_flags=["LIVE_PROVIDER_CALL_FAILED"],
                latency_ms=res.latency_ms,
                cost_usd=0.0,
                model_used=res.model_name,
                provider_mode="LIVE_ERROR",
                is_error=True,
            )

        parsed: _StructuredLLMPayload = res.parsed  # type: ignore[assignment]
        est_cost = round((res.tokens_used / 1000.0) * 0.0005, 6)
        return AIVerificationResponse(
            decision=parsed.decision.upper(),
            confidence=parsed.confidence,
            rationale=parsed.rationale,
            evidence=parsed.evidence,
            entity_match=parsed.entity_match,
            amount_assessment=parsed.amount_assessment,
            date_assessment=parsed.date_assessment,
            risk_flags=parsed.risk_flags,
            latency_ms=res.latency_ms,
            cost_usd=est_cost,
            model_used=res.model_name,
            provider_mode=f"LIVE:{res.provider.upper()}",
            is_error=False,
        )


def build_reconciliation_verifier(config: AIVerificationConfig | None = None) -> BaseReconciliationVerifier:
    cfg = config or get_reconciliation_config().ai_verification
    if cfg.provider.lower() == "live":
        return LiveReconciliationVerifier(model_override=cfg.model)
    return MockReconciliationVerifier(acceptance_threshold=cfg.acceptance_threshold)


class AIVerifier:
    """Runs advisory AI verification on mid-band candidate pairs."""

    def __init__(
        self,
        provider: BaseReconciliationVerifier | None = None,
        acceptance_threshold: float | None = None,
        config: AIVerificationConfig | None = None,
    ):
        cfg = config or get_reconciliation_config().ai_verification
        self.acceptance_threshold = (
            acceptance_threshold if acceptance_threshold is not None else cfg.acceptance_threshold
        )
        self.provider = provider or build_reconciliation_verifier(cfg)
        self.total_latency_ms: float = 0.0
        self.total_cost_usd: float = 0.0
        self.failed_count: int = 0
        self.last_model_used: str = cfg.model
        self.provider_mode: str = self.provider.provider_mode

    def verify_candidates(
        self, mid_band: list[CandidatePair]
    ) -> tuple[list[CandidatePair], list[tuple[CandidatePair, AIVerificationResult]]]:
        verified: list[CandidatePair] = []
        rejected: list[tuple[CandidatePair, AIVerificationResult]] = []

        for pair in mid_band:
            resp = self.provider.verify(pair)
            self.total_latency_ms += resp.latency_ms
            self.total_cost_usd += resp.cost_usd
            self.last_model_used = resp.model_used
            self.provider_mode = resp.provider_mode

            if resp.is_error:
                self.failed_count += 1

            is_match = (not resp.is_error) and resp.decision == "MATCH" and resp.confidence >= self.acceptance_threshold
            result = AIVerificationResult(
                is_match=is_match,
                confidence=resp.confidence,
                reasoning=resp.rationale,
                evidence=resp.evidence,
                risk_flags=resp.risk_flags,
                latency_ms=resp.latency_ms,
                cost_usd=resp.cost_usd,
                model_used=resp.model_used,
                provider_mode=resp.provider_mode,
                is_error=resp.is_error,
            )

            pair.metadata["ai_provider_mode"] = resp.provider_mode
            pair.metadata["ai_model"] = resp.model_used
            pair.metadata["ai_latency_ms"] = resp.latency_ms
            pair.metadata["ai_cost_usd"] = resp.cost_usd
            pair.metadata["ai_rationale"] = resp.rationale
            pair.metadata["ai_evidence"] = resp.evidence
            pair.metadata["ai_risk_flags"] = resp.risk_flags
            pair.metadata["ai_confidence"] = resp.confidence

            if is_match:
                pair.stage = MatchStage.AI_VERIFIED
                pair.score = resp.confidence
                verified.append(pair)
            else:
                rejected.append((pair, result))

        return verified, rejected
