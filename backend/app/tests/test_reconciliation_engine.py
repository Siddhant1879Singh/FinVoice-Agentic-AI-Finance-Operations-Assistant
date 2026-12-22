"""Comprehensive tests for FinVoice 2.0 Multi-Source Reconciliation Engine, Canonical Accounting, APIs & Agents."""

from datetime import date
from decimal import Decimal

from app.reconciliation.accounting import CanonicalAccountant
from app.reconciliation.config import ReconciliationConfig
from app.reconciliation.evaluation import ReconciliationEvaluator
from app.reconciliation.ingestion import CSVSchemaError, parse_csv_bytes
from app.reconciliation.matching import CandidateGenerator, ExactMatcher, FuzzyScorer
from app.reconciliation.normalization import RecordNormalizer
from app.reconciliation.pipeline import ReconciliationPipeline
from app.reconciliation.schemas import (
    CandidatePair,
    ExceptionReason,
    FeatureScores,
    MatchStage,
    NormalizedRecord,
    ResolutionStatus,
    SourceType,
)
from app.reconciliation.synthetic import SyntheticDataGenerator
from app.reconciliation.validation import DeterministicValidator
from app.reconciliation.verification import AIVerifier, LiveReconciliationVerifier
from app.tests.conftest import auth_headers_for_role


def test_normalization_decimal_currency_date_and_canonical_entity():
    norm = RecordNormalizer()
    assert norm.normalize_amount("$1,250.50") == Decimal("1250.50")
    assert norm.normalize_amount("(420.00)") == Decimal("420.00")
    assert norm.normalize_currency("₹") == "INR"
    assert norm.normalize_currency("$") == "USD"
    assert norm.normalize_date("03/15/2025") == date(2025, 3, 15)
    assert norm.normalize_date("2025-03-15") == date(2025, 3, 15)

    rec = norm.normalize_bank_record({
        "transaction_id": "B-1",
        "value_date": "03/15/2025",
        "settled_amount": "$1,500.00",
        "currency_code": "$",
        "statement_narrative": "AWS*US-EAST-1 Inc.",
        "ref_code": "ref-100",
    })
    assert rec.canonical_entity == "AMAZON WEB SERVICES INC"
    assert rec.amount == Decimal("1500.00")
    assert rec.currency == "USD"
    assert rec.reference_id == "REF-100"


def test_candidate_generation_three_blocking_signals_and_miss_reasons():
    gen = CandidateGenerator()
    r_led = NormalizedRecord(
        id="L1", source=SourceType.LEDGER, date=date(2025, 1, 10),
        amount=Decimal("1000.00"), currency="USD", counterparty="AMAZON WEB SERVICES",
        canonical_entity="AMAZON WEB SERVICES INC", reference_id="INV-998877",
    )
    r_bank_ref = NormalizedRecord(
        id="B1", source=SourceType.BANK, date=date(2025, 2, 20),
        amount=Decimal("1000.00"), currency="USD", counterparty="AMZN",
        reference_id="INV-998877",
    )
    r_bank_cur = NormalizedRecord(
        id="B2", source=SourceType.BANK, date=date(2025, 1, 10),
        amount=Decimal("1000.00"), currency="EUR", counterparty="AMAZON WEB SERVICES",
    )
    pairs = gen.generate([r_led, r_bank_ref, r_bank_cur])
    assert len(pairs) == 1
    assert "reference_match" in pairs[0].matched_on
    assert any("Currency mismatch" in m for m in gen.get_miss_reasons("BANK:B2"))


def test_exact_matching_and_fuzzy_scoring_weights():
    r1 = NormalizedRecord(
        id="L1", source=SourceType.LEDGER, date=date(2025, 1, 10),
        amount=Decimal("500.00"), currency="USD", counterparty="STRIPE",
    )
    r2 = NormalizedRecord(
        id="B1", source=SourceType.BANK, date=date(2025, 1, 10),
        amount=Decimal("500.00"), currency="USD", counterparty="STRIPE",
    )
    exact, unmatched = ExactMatcher().match([r1, r2])
    assert len(exact) == 1
    assert len(unmatched) == 0
    assert exact[0].score == 1.0

    # Custom weights test
    cfg = ReconciliationConfig.load(overrides={"scoring": {"weight_name": 0.5, "weight_amount": 0.3, "weight_date": 0.2}})
    scorer = FuzzyScorer(cfg.scoring)
    pair = CandidatePair(
        record_a=r1, record_b=r2, score=0.0,
        feature_scores=FeatureScores(
            name_similarity=0.0, amount_proximity=0.0, date_proximity=0.0,
            composite_score=0.0, amount_diff=Decimal("0.00"), date_diff_days=0,
        ),
        matched_on=["proximity_window"], stage=MatchStage.FUZZY_DIRECT,
    )
    scored = scorer.score_candidates([pair])
    assert scored[0].score == 1.0


def test_deterministic_validator_currency_and_decimal_tolerances():
    validator = DeterministicValidator()
    r_usd = NormalizedRecord(
        id="L1", source=SourceType.LEDGER, date=date(2025, 1, 10),
        amount=Decimal("1000.00"), currency="USD", counterparty="STRIPE",
    )
    r_eur = NormalizedRecord(
        id="B1", source=SourceType.BANK, date=date(2025, 1, 10),
        amount=Decimal("1000.00"), currency="EUR", counterparty="STRIPE",
    )
    pair_cur = CandidatePair(
        record_a=r_usd, record_b=r_eur, score=0.95,
        feature_scores=FeatureScores(
            name_similarity=1.0, amount_proximity=1.0, date_proximity=1.0,
            composite_score=0.95, amount_diff=Decimal("0.00"), date_diff_days=0,
        ),
        matched_on=["proximity_window"], stage=MatchStage.AI_VERIFIED,
    )
    res = validator.validate(pair_cur, set())
    assert not res.is_valid
    assert any("Currency mismatch" in c for c in res.failed_checks)

    # Same-source guard
    r_led2 = r_usd.model_copy(update={"id": "L2"})
    pair_same = pair_cur.model_copy(update={"record_b": r_led2})
    res_same = validator.validate(pair_same, set())
    assert not res_same.is_valid
    assert any("Same source" in c for c in res_same.failed_checks)


def test_live_ai_verifier_never_silently_fakes_mock_success(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    r1 = NormalizedRecord(
        id="L1", source=SourceType.LEDGER, date=date(2025, 1, 10),
        amount=Decimal("1000.00"), currency="USD", counterparty="STRIPE",
    )
    r2 = NormalizedRecord(
        id="B1", source=SourceType.BANK, date=date(2025, 1, 11),
        amount=Decimal("1000.00"), currency="USD", counterparty="STRIPE PAYMENTS",
    )
    pair = CandidatePair(
        record_a=r1, record_b=r2, score=0.72,
        feature_scores=FeatureScores(
            name_similarity=0.7, amount_proximity=1.0, date_proximity=0.9,
            composite_score=0.72, amount_diff=Decimal("0.00"), date_diff_days=1,
        ),
        matched_on=["proximity_window"], stage=MatchStage.FUZZY_DIRECT,
    )
    verifier = LiveReconciliationVerifier()
    # Force unconfigured check
    verifier.llm_service.settings.openai_api_key = None
    verifier.llm_service.settings.google_api_key = None
    resp = verifier.verify(pair)
    assert resp.is_error is True
    assert resp.decision == "NO_MATCH"
    assert resp.provider_mode == "LIVE_ERROR"


def test_collision_handling_superseded_and_double_counting_prevention():
    """Verify:
    1. Competing bank records B-201 & B-202 for Ledger L-101 produce 1 RESOLVED and 1 SUPERSEDED.
    2. A $1,000 transaction across Ledger + Bank + Invoice produces canonical value $1,000 (not $3,000).
    """
    pipeline = ReconciliationPipeline()
    ledger = [
        {"ledger_id": "L-101", "posting_date": "2025-03-01", "amount": "1000.00", "currency": "USD", "vendor_account": "Stripe Inc", "reference": "REF-101"}
    ]
    bank = [
        {"transaction_id": "B-201", "value_date": "2025-03-01", "settled_amount": "1000.00", "currency_code": "USD", "statement_narrative": "Stripe Inc", "ref_code": "REF-101"},
        {"transaction_id": "B-202", "value_date": "2025-03-02", "settled_amount": "1000.00", "currency_code": "USD", "statement_narrative": "Stripe Payments", "ref_code": "REF-101"},
    ]
    invoice = [
        {"internal_invoice_id": "I-301", "invoice_date": "2025-03-01", "total_amount": "1000.00", "billing_currency": "USD", "supplier_name": "Stripe Inc", "invoice_number": "REF-101"}
    ]

    result = pipeline.run(ledger, bank, invoice)
    assert len(result.superseded_decisions) >= 1
    assert all(d.status == ResolutionStatus.SUPERSEDED for d in result.superseded_decisions)

    # Canonical accounting: L-101 + B-201 + I-301 = 1 canonical tx of $1,000; B-202 is unmatched ($1,000)
    acct = result.accounting_summary
    assert acct is not None
    # Source sum is $4,000, but matched canonical value is $1,000 (not $3,000!)
    assert acct.total_source_value == Decimal("4000.00")
    assert acct.matched_canonical_value == Decimal("1000.00")
    assert acct.fully_reconciled_transactions == 1


def test_duplicate_clone_detection_and_exception_investigation():
    pipeline = ReconciliationPipeline()
    ledger = [
        {"ledger_id": "L-1", "posting_date": "2025-03-01", "amount": "750.00", "currency": "USD", "vendor_account": "Datadog Inc"},
        {"ledger_id": "L-99", "posting_date": "2025-03-01", "amount": "9999.00", "currency": "USD", "vendor_account": "Unknown Orphan Vendor"},
    ]
    bank = [
        {"transaction_id": "B-1", "value_date": "2025-03-01", "settled_amount": "750.00", "currency_code": "USD", "statement_narrative": "Datadog Inc"},
        {"transaction_id": "B-1-DUP", "value_date": "2025-03-01", "settled_amount": "750.00", "currency_code": "USD", "statement_narrative": "Datadog Inc"},
    ]
    result = pipeline.run(ledger, bank, [])
    reasons = {e.record_id: e.reason_code for e in result.exception_queue}
    assert reasons["BANK:B-1-DUP"] == ExceptionReason.LIKELY_DUPLICATE.value
    assert reasons["LEDGER:L-99"] == ExceptionReason.NO_CANDIDATE.value
    assert len(result.audit_trail.entries) > 0


def test_synthetic_benchmark_and_evaluator_reproducibility():
    gen1 = SyntheticDataGenerator(seed=42)
    ds1 = gen1.generate(num_transactions=30)
    pipeline = ReconciliationPipeline()
    res = pipeline.run(ds1.ledger_records, ds1.bank_records, ds1.invoice_records)
    metrics = ReconciliationEvaluator(ds1.ground_truth_store).evaluate_pipeline_result(res, is_synthetic=True)

    assert metrics.is_synthetic_benchmark is True
    assert metrics.silent_drop_count == 0
    assert metrics.duplicate_escape_rate == 0.0
    assert metrics.critical_error_rate == 0.0
    assert metrics.precision >= 0.85
    assert metrics.recall >= 0.80
    assert metrics.f1_score >= 0.80


def test_csv_schema_validation_errors():
    bad_csv = b"wrong_col1,wrong_col2\n1,2\n"
    try:
        parse_csv_bytes(SourceType.LEDGER, bad_csv)
        assert False, "Expected CSVSchemaError"
    except CSVSchemaError as exc:
        assert "Missing required LEDGER CSV columns" in str(exc)


def test_reconciliation_api_endpoints_rbac_and_assistant(client, db_session):
    viewer_headers = auth_headers_for_role(db_session, "viewer@finvoice.ai")
    analyst_headers = auth_headers_for_role(db_session, "analyst@finvoice.ai")

    # 1. Viewer cannot trigger reconciliation
    r_forbidden = client.post(
        "/api/reconciliation/run-database",
        json={"name": "Unauthorized Run"},
        headers=viewer_headers,
    )
    assert r_forbidden.status_code == 403

    # 2. Analyst runs database reconciliation
    r_db = client.post(
        "/api/reconciliation/run-database",
        json={"name": "Test DB Recon"},
        headers=analyst_headers,
    )
    assert r_db.status_code == 200
    run_data = r_db.json()
    run_id = run_data["id"]
    assert run_data["total_records"] > 0

    # 3. Run synthetic evaluation
    r_eval = client.post(
        "/api/reconciliation/evaluate",
        json={"name": "API Benchmark", "seed": 42, "num_transactions": 25},
        headers=analyst_headers,
    )
    assert r_eval.status_code == 200
    eval_data = r_eval.json()
    assert eval_data["is_synthetic_benchmark"] is True
    assert eval_data["metrics"]["silent_drop_count"] == 0

    # 4. List canonical transactions & inspect detail
    r_txs = client.get(f"/api/reconciliation/transactions?run_id={run_id}", headers=viewer_headers)
    assert r_txs.status_code == 200
    tx_items = r_txs.json()["items"]
    assert len(tx_items) > 0
    r_tx_detail = client.get(f"/api/reconciliation/transactions/{tx_items[0]['id']}", headers=viewer_headers)
    assert r_tx_detail.status_code == 200
    assert "source_records" in r_tx_detail.json()

    # 5. List exceptions & resolve one
    r_exc = client.get("/api/reconciliation/exceptions", headers=viewer_headers)
    assert r_exc.status_code == 200
    exc_items = r_exc.json()["items"]
    if exc_items:
        exc_id = exc_items[0]["id"]
        # Viewer cannot resolve
        r_exc_forbid = client.post(
            f"/api/reconciliation/exceptions/{exc_id}/resolve",
            json={"review_status": "RESOLVED", "reviewer_note": "Test"},
            headers=viewer_headers,
        )
        assert r_exc_forbid.status_code == 403

        r_exc_ok = client.post(
            f"/api/reconciliation/exceptions/{exc_id}/resolve",
            json={"review_status": "RESOLVED", "reviewer_note": "Verified wire fee variance"},
            headers=analyst_headers,
        )
        assert r_exc_ok.status_code == 200
        assert r_exc_ok.json()["review_status"] == "RESOLVED"

    # 6. Download CSV report
    r_rep = client.get(f"/api/reconciliation/runs/{run_id}/report", headers=viewer_headers)
    assert r_rep.status_code == 200
    assert "canonical_key,counterparty" in r_rep.text

    # 7. Analytics endpoint
    r_ana = client.get("/api/reconciliation/analytics", headers=viewer_headers)
    assert r_ana.status_code == 200
    assert r_ana.json()["live_operational"]["total_runs"] >= 1
    assert r_ana.json()["offline_evaluation"]["total_eval_runs"] >= 1

    # 8. AI Assistant grounded query on latest reconciliation run
    r_chat = client.post(
        "/api/assistant/chat",
        json={"message": "Summarize the latest reconciliation run."},
        headers=analyst_headers,
    )
    assert r_chat.status_code == 200
    chat_json = r_chat.json()
    assert chat_json["detected_intent"] == "multi_source_reconciliation_query"
    assert "Latest Reconciliation Run" in chat_json["final_response"]
