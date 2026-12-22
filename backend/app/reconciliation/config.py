"""YAML-driven configuration loader for the FinVoice Reconciliation Engine."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, model_validator
import yaml


class RouterConfig(BaseModel):
    high_confidence: float = 0.85
    mid_band_min: float = 0.50


class AIVerificationConfig(BaseModel):
    acceptance_threshold: float = 0.75
    provider: str = "mock"  # "mock" or "live"
    model: str = "gemini-2.0-flash"
    max_retries: int = 2
    timeout_seconds: float = 15.0


class ValidatorConfig(BaseModel):
    max_amount_abs_tolerance: float = 28.0
    max_amount_pct_tolerance: float = 0.05
    max_date_tolerance_days: int = 10


class CandidateGenerationConfig(BaseModel):
    max_date_diff_days: int = 14
    max_amount_pct_diff: float = 0.20
    max_amount_abs_diff: float = 60.0
    enable_reference_blocking: bool = True
    enable_entity_blocking: bool = True
    enable_proximity_blocking: bool = True


class ScoringConfig(BaseModel):
    weight_name: float = 0.40
    weight_amount: float = 0.40
    weight_date: float = 0.20

    @model_validator(mode="after")
    def _validate_weights(self) -> "ScoringConfig":
        total = self.weight_name + self.weight_amount + self.weight_date
        if total <= 0:
            raise ValueError("Scoring weights must sum to a positive value.")
        return self


class NormalizationConfig(BaseModel):
    strip_corporate_suffixes: bool = True
    clean_punctuation: bool = True
    date_format: str = "ISO8601"
    currency_standard: str = "ISO4217"


class ReconciliationConfig(BaseModel):
    router: RouterConfig = Field(default_factory=RouterConfig)
    ai_verification: AIVerificationConfig = Field(default_factory=AIVerificationConfig)
    validator: ValidatorConfig = Field(default_factory=ValidatorConfig)
    candidate_generation: CandidateGenerationConfig = Field(default_factory=CandidateGenerationConfig)
    scoring: ScoringConfig = Field(default_factory=ScoringConfig)
    normalization: NormalizationConfig = Field(default_factory=NormalizationConfig)

    @classmethod
    def load(
        cls,
        config_path: str | Path | None = None,
        overrides: dict[str, Any] | None = None,
    ) -> "ReconciliationConfig":
        config_data: dict[str, Any] = {}
        default_path = Path(__file__).resolve().parents[2] / "configs" / "reconciliation.yaml"
        target_path = Path(config_path) if config_path else default_path

        if target_path.exists():
            with open(target_path, "r", encoding="utf-8") as f:
                loaded = yaml.safe_load(f) or {}
                if isinstance(loaded, dict):
                    config_data.update(loaded)

        if overrides:
            for key, value in overrides.items():
                if isinstance(value, dict) and isinstance(config_data.get(key), dict):
                    merged = dict(config_data[key])
                    merged.update(value)
                    config_data[key] = merged
                else:
                    config_data[key] = value

        return cls.model_validate(config_data)


_CONFIG_INSTANCE: ReconciliationConfig | None = None


def get_reconciliation_config(
    reload: bool = False,
    overrides: dict[str, Any] | None = None,
) -> ReconciliationConfig:
    global _CONFIG_INSTANCE
    if _CONFIG_INSTANCE is None or reload or overrides is not None:
        _CONFIG_INSTANCE = ReconciliationConfig.load(overrides=overrides)
    return _CONFIG_INSTANCE


def reset_reconciliation_config() -> ReconciliationConfig:
    global _CONFIG_INSTANCE
    _CONFIG_INSTANCE = ReconciliationConfig.load()
    return _CONFIG_INSTANCE
