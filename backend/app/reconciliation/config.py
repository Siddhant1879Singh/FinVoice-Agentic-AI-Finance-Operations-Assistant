"""YAML-driven configuration loader with strict validation for the FinVoice Reconciliation Engine."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator
import yaml


class RouterConfig(BaseModel):
    high_confidence: float = Field(default=0.85, ge=0.0, le=1.0)
    mid_band_min: float = Field(default=0.50, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _check_ordering(self) -> "RouterConfig":
        if self.mid_band_min >= self.high_confidence:
            raise ValueError(
                f"router.mid_band_min ({self.mid_band_min}) must be strictly less than "
                f"router.high_confidence ({self.high_confidence})."
            )
        return self


class AIVerificationConfig(BaseModel):
    acceptance_threshold: float = Field(default=0.75, ge=0.0, le=1.0)
    provider: Literal["mock", "live"] = "mock"
    model: str = Field(default="gemini-2.0-flash", min_length=1)
    max_retries: int = Field(default=2, ge=0, le=10)
    timeout_seconds: float = Field(default=15.0, gt=0.0, le=120.0)


class ValidatorConfig(BaseModel):
    max_amount_abs_tolerance: float = Field(default=28.0, ge=0.0)
    max_amount_pct_tolerance: float = Field(default=0.05, ge=0.0, le=1.0)
    max_date_tolerance_days: int = Field(default=10, ge=0, le=365)


class CandidateGenerationConfig(BaseModel):
    max_date_diff_days: int = Field(default=14, ge=0, le=365)
    max_amount_pct_diff: float = Field(default=0.20, ge=0.0, le=1.0)
    max_amount_abs_diff: float = Field(default=60.0, ge=0.0)
    enable_reference_blocking: bool = True
    enable_entity_blocking: bool = True
    enable_proximity_blocking: bool = True


class ScoringConfig(BaseModel):
    """Feature weights for RapidFuzz composite scoring.

    Weights are nonnegative and normalized to sum to 1.0 during scoring.
    """

    weight_name: float = Field(default=0.40, ge=0.0, le=1.0)
    weight_amount: float = Field(default=0.40, ge=0.0, le=1.0)
    weight_date: float = Field(default=0.20, ge=0.0, le=1.0)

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
        target_path = Path(config_path) if config_path is not None else default_path

        if config_path is not None and not target_path.exists():
            raise FileNotFoundError(f"Reconciliation configuration file not found: {target_path}")

        if target_path.exists():
            try:
                with open(target_path, "r", encoding="utf-8") as f:
                    loaded = yaml.safe_load(f)
            except yaml.YAMLError as exc:
                raise ValueError(f"Malformed YAML in reconciliation config '{target_path}': {exc}") from exc

            if loaded is None:
                loaded = {}
            if not isinstance(loaded, dict):
                raise ValueError(
                    f"Reconciliation config '{target_path}' must contain a top-level YAML mapping."
                )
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
