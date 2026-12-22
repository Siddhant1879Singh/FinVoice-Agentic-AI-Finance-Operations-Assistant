"""Production-hardening, edge-case validation, config safety, and readiness tests."""

from datetime import date
from decimal import Decimal
import os
from pathlib import Path

from pydantic import ValidationError
import pytest

from app.core.config import Settings
from app.reconciliation.config import ReconciliationConfig
from app.reconciliation.matching import CandidateGenerator
from app.reconciliation.schemas import CandidatePair, FeatureScores, MatchStage, NormalizedRecord, SourceType
from app.reconciliation.synthetic import SyntheticDataGenerator
from app.reconciliation.validation import DeterministicValidator


def _make_pair(a: NormalizedRecord, b: NormalizedRecord) -> CandidatePair:
    diff = abs(a.amount - b.amount)
    return CandidatePair(
        record_a=a,
        record_b=b,
        score=0.90,
        feature_scores=FeatureScores(
            name_similarity=1.0,
            amount_proximity=0.9,
            date_proximity=1.0,
            composite_score=0.9,
            amount_diff=diff,
            date_diff_days=abs((a.date - b.date).days),
        ),
        matched_on=["proximity_window"],
        stage=MatchStage.FUZZY_DIRECT,
    )


def test_small_amount_large_percentage_mismatch_rejected():
    """$10 vs $15 has $5 abs diff (< $28) but 33.3% pct diff (> 5%) -> MUST FAIL."""
    validator = DeterministicValidator()
    r1 = NormalizedRecord(
        id="L-SM", source=SourceType.LEDGER, date=date(2025, 4, 1),
        amount=Decimal("10.00"), currency="USD", counterparty="STRIPE",
    )
    r2 = NormalizedRecord(
        id="B-SM", source=SourceType.BANK, date=date(2025, 4, 1),
        amount=Decimal("15.00"), currency="USD", counterparty="STRIPE",
    )
    res = validator.validate(_make_pair(r1, r2), set())
    assert not res.is_valid
    assert any("pct tolerance" in c for c in res.failed_checks)


def test_both_abs_and_pct_failures_reported_together():
    """$100 vs $200 fails BOTH abs ($28) AND pct (5%) tolerances."""
    validator = DeterministicValidator()
    r1 = NormalizedRecord(
        id="L-1", source=SourceType.LEDGER, date=date(2025, 4, 1),
        amount=Decimal("100.00"), currency="USD", counterparty="STRIPE",
    )
    r2 = NormalizedRecord(
        id="B-1", source=SourceType.BANK, date=date(2025, 4, 1),
        amount=Decimal("200.00"), currency="USD", counterparty="STRIPE",
    )
    res = validator.validate(_make_pair(r1, r2), set())
    assert not res.is_valid
    assert any("abs tolerance" in c for c in res.failed_checks)
    assert any("pct tolerance" in c for c in res.failed_checks)


def test_zero_value_and_negative_sign_mismatch():
    validator = DeterministicValidator()
    r_z1 = NormalizedRecord(
        id="L-Z1", source=SourceType.LEDGER, date=date(2025, 4, 1),
        amount=Decimal("0.00"), currency="USD", counterparty="STRIPE",
    )
    r_z2 = r_z1.model_copy(update={"id": "B-Z2", "source": SourceType.BANK})
    assert validator.validate(_make_pair(r_z1, r_z2), set()).is_valid

    r_nonzero = r_z2.model_copy(update={"amount": Decimal("5.00")})
    res_z = validator.validate(_make_pair(r_z1, r_nonzero), set())
    assert not res_z.is_valid
    assert any("pct tolerance" in c for c in res_z.failed_checks)

    r_pos = r_z1.model_copy(update={"amount": Decimal("100.00")})
    r_neg = r_z2.model_copy(update={"amount": Decimal("-100.00")})
    res_sign = validator.validate(_make_pair(r_pos, r_neg), set())
    assert not res_sign.is_valid
    assert any("Sign mismatch" in c for c in res_sign.failed_checks)


def test_yaml_config_validation_and_error_handling(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        ReconciliationConfig.load(config_path=tmp_path / "missing.yaml")

    bad_yaml = tmp_path / "bad.yaml"
    bad_yaml.write_text("router: [unclosed", encoding="utf-8")
    with pytest.raises(ValueError, match="Malformed YAML"):
        ReconciliationConfig.load(config_path=bad_yaml)

    list_yaml = tmp_path / "list.yaml"
    list_yaml.write_text("- item1\n- item2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="top-level YAML mapping"):
        ReconciliationConfig.load(config_path=list_yaml)

    with pytest.raises(ValidationError):
        ReconciliationConfig.load(overrides={"router": {"mid_band_min": 0.90, "high_confidence": 0.85}})

    with pytest.raises(ValidationError):
        ReconciliationConfig.load(overrides={"scoring": {"weight_name": 0.0, "weight_amount": 0.0, "weight_date": 0.0}})

    with pytest.raises(ValidationError):
        ReconciliationConfig.load(overrides={"ai_verification": {"provider": "invalid_provider"}})


def test_config_loads_from_different_cwd(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cfg = ReconciliationConfig.load()
    assert cfg.router.high_confidence == 0.85
    assert cfg.router.mid_band_min == 0.50


def test_production_settings_reject_insecure_defaults():
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(
            app_env="production",
            secret_key="finvoice-dev-secret-key-change-in-production-32chars",
            database_url="postgresql+psycopg://user:pass@ep-test-pooler.us-east-2.aws.neon.tech/neondb",
            allow_ephemeral_storage=True,
        )

    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(
            app_env="production",
            secret_key="a-strong-random-production-secret-key-over-32-chars",
            cors_origins="*",
            database_url="postgresql+psycopg://user:pass@ep-test-pooler.us-east-2.aws.neon.tech/neondb",
            allow_ephemeral_storage=True,
        )

    with pytest.raises(ValidationError, match="SQLite"):
        Settings(
            app_env="production",
            secret_key="a-strong-random-production-secret-key-over-32-chars",
            cors_origins="https://finvoice.vercel.app",
            database_url="sqlite:///./finvoice_dev.db",
            allow_ephemeral_storage=True,
        )

    with pytest.raises(ValidationError, match="STORAGE_PROVIDER"):
        Settings(
            app_env="production",
            secret_key="a-strong-random-production-secret-key-over-32-chars",
            cors_origins="https://finvoice.vercel.app",
            database_url="postgresql+psycopg://user:pass@ep-test-pooler.us-east-2.aws.neon.tech/neondb",
            storage_provider="local",
            allow_ephemeral_storage=False,
        )

    with pytest.raises(ValidationError, match="R2_ENDPOINT_URL"):
        Settings(
            app_env="production",
            secret_key="a-strong-random-production-secret-key-over-32-chars",
            cors_origins="https://finvoice.vercel.app",
            database_url="postgresql+psycopg://user:pass@ep-test-pooler.us-east-2.aws.neon.tech/neondb",
            storage_provider="r2",
        )


def test_neon_database_url_normalization_and_alembic_unpooled():
    s = Settings(
        app_env="production",
        secret_key="a-strong-random-production-secret-key-over-32-chars",
        cors_origins="https://finvoice.vercel.app",
        database_url="postgres://u:p@ep-cool-pooler.us-east-2.aws.neon.tech/neondb",
        database_url_unpooled="postgresql://u:p@ep-cool.us-east-2.aws.neon.tech/neondb",
        allow_ephemeral_storage=True,
    )
    assert s.database_url == "postgresql+psycopg://u:p@ep-cool-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require"
    assert s.alembic_database_url == "postgresql+psycopg://u:p@ep-cool.us-east-2.aws.neon.tech/neondb?sslmode=require"


def test_health_and_readiness_endpoints(client):
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["version"] == "2.0.0"

    r_ready = client.get("/ready")
    assert r_ready.status_code == 200
    assert r_ready.json()["status"] == "ready"
    assert r_ready.json()["database"] == "ok"
    assert r_ready.json()["storage"]["status"] == "ok"


def test_indexed_candidate_generation_scales_cleanly():
    ds = SyntheticDataGenerator(seed=101).generate(num_transactions=120)
    from app.reconciliation.normalization import RecordNormalizer

    records = RecordNormalizer().normalize_batch(ds.ledger_records, ds.bank_records, ds.invoice_records)
    pairs = CandidateGenerator().generate(records)
    # 120 transactions produce ~350 records; indexed blocking should return real candidate pairs without error
    assert len(pairs) >= 120
