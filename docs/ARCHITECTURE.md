# FinVoice 2.0 Architecture

## High-Level Design

FinVoice separates **deterministic financial authority** from **advisory AI intelligence**:

- **Deterministic ownership**: Arithmetic (`Decimal`), currency consistency, amount/date tolerances, RBAC, SHA-256 approval payload binding, duplicate detection, collision resolution (`SUPERSEDED`), and canonical accounting.
- **Advisory AI ownership**: Intent classification, natural-language explanation, RAG policy synthesis, and mid-band ambiguous candidate verification.

## Multi-Source Reconciliation Pipeline (`backend/app/reconciliation/`)

1. **Ingestion (`ingestion.py`)**: Strict CSV schema validation/preview and live database adapters (`LEDGER`, `BANK`, `INVOICE`).
2. **Normalization (`normalization.py`)**: Date normalization, ISO-4217 currency mapping, `Decimal` amount parsing, legal suffix stripping, and canonical vendor alias mapping.
3. **Indexed Candidate Generation (`matching.py`)**: Reference ID buckets, Canonical Entity buckets, and date-sorted sliding proximity windows with miss-reason tracking (avoids unnecessary O(n²) comparisons).
4. **Exact Matching (`matching.py`)**: Deterministic exact cross-source matches (no LLM calls).
5. **Fuzzy Scoring (`matching.py`)**: RapidFuzz token sort scoring with YAML-configurable normalized weights (`weight_name`, `weight_amount`, `weight_date`).
6. **Confidence Router (`pipeline.py`)**:
   - `score >= high_confidence (0.85)` → direct validation proposal
   - `mid_band_min (0.50) <= score < high_confidence` → advisory AI verification
   - `score < mid_band_min` → exception investigation
7. **AI Verification (`verification.py`)**: Structured output via `MockReconciliationVerifier` (offline/test) or `LiveReconciliationVerifier` (uses FinVoice `LLMProviderService`). Failed live calls return `LIVE_ERROR` and never silently substitute mock success.
8. **Deterministic Validation (`validation.py`)**: Independent `Decimal` checks for currency match, sign match, absolute AND percentage amount tolerances, date tolerance, duplicate clones, duplicate commits, and same-source guards.
9. **Collision Resolution (`controller.py`)**: Global proposal ranking; losing candidates are explicitly persisted as `SUPERSEDED` with winning candidate metadata.
10. **Canonical Accounting (`accounting.py`)**: Union-Find grouping prevents double-counting ($1,000 across Ledger + Bank + Invoice = $1,000 canonical transaction value).
11. **Exception Investigation (`investigation.py`)**: Reason-coded escalation items (`NO_CANDIDATE`, `AMBIGUOUS`, `LOW_CONFIDENCE`, `LIKELY_DUPLICATE`, `VALIDATION_FAILED`, `SUPERSEDED`) with closest candidates and suggested actions.
