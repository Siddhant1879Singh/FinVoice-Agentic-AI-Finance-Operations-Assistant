"""PromptVersion, EvaluationRun, and EvaluationCaseResult ORM models."""

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, generate_uuid


class PromptVersion(Base, TimestampMixin):
    __tablename__ = "prompt_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    agent_name: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (Index("ix_prompt_versions_agent", "agent_name", "version"),)


class EvaluationRun(Base, TimestampMixin):
    __tablename__ = "evaluation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False, default="v1.0")
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    passed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    task_completion_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    tool_selection_accuracy: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    financial_correctness: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    groundedness_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    unsupported_claim_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    approval_compliance_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    avg_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    p95_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    summary_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    results = relationship("EvaluationCaseResult", back_populates="run", cascade="all, delete-orphan")


class EvaluationCaseResult(Base, TimestampMixin):
    __tablename__ = "evaluation_case_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False
    )
    case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt_text: Mapped[str] = mapped_column(Text, nullable=False)
    expected_intent: Mapped[str] = mapped_column(String(64), nullable=False)
    predicted_intent: Mapped[str] = mapped_column(String(64), nullable=False)
    expected_tools: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    used_tools: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    financial_correct: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    groundedness_score: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    judge_reasoning: Mapped[str] = mapped_column(Text, nullable=False, default="")
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    tokens_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    run = relationship("EvaluationRun", back_populates="results")

    __table_args__ = (Index("ix_eval_results_run_id", "run_id"),)
