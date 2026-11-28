"""Evaluation API routes — trigger, list, and retrieve evaluation runs."""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ResourceNotFoundError
from app.core.security import UserRole, get_current_user, require_roles
from app.database.models import EvaluationCaseResult, EvaluationRun, User
from app.database.session import get_db
from app.evaluation.runner import run_evaluation

router = APIRouter(prefix="/api/evaluation", tags=["Evaluation"])


class RunEvaluationRequest(BaseModel):
    name: str = "default_benchmark"
    prompt_version: str = "v1.0"
    model_name: str = "local_fallback"
    categories: list[str] | None = None
    case_ids: list[str] | None = None
    max_cases: int | None = None


@router.post("/run")
def trigger_evaluation(
    body: RunEvaluationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    """Run evaluation benchmark. Admin only."""
    return run_evaluation(
        db,
        name=body.name,
        prompt_version=body.prompt_version,
        model_name=body.model_name,
        categories=body.categories,
        case_ids=body.case_ids,
        max_cases=body.max_cases,
        user_id=current_user.id,
        user_role=current_user.role,
    )


@router.get("/runs")
def list_evaluation_runs(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    """List recent evaluation runs."""
    runs = db.scalars(
        select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(limit)
    ).all()
    return {
        "count": len(runs),
        "runs": [
            {
                "id": r.id,
                "name": r.name,
                "prompt_version": r.prompt_version,
                "model_name": r.model_name,
                "total_cases": r.total_cases,
                "passed_cases": r.passed_cases,
                "task_completion_rate": r.task_completion_rate,
                "tool_selection_accuracy": r.tool_selection_accuracy,
                "financial_correctness": r.financial_correctness,
                "groundedness_score": r.groundedness_score,
                "approval_compliance_rate": r.approval_compliance_rate,
                "avg_latency_ms": r.avg_latency_ms,
                "p95_latency_ms": r.p95_latency_ms,
                "created_at": r.created_at,
            }
            for r in runs
        ],
    }


@router.get("/runs/{run_id}")
def get_evaluation_run(
    run_id: str,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    """Get detailed results for a specific evaluation run."""
    run = db.get(EvaluationRun, run_id)
    if not run:
        raise ResourceNotFoundError("EvaluationRun", run_id)

    case_results = db.scalars(
        select(EvaluationCaseResult)
        .where(EvaluationCaseResult.run_id == run_id)
        .order_by(EvaluationCaseResult.case_id)
    ).all()

    return {
        "id": run.id,
        "name": run.name,
        "prompt_version": run.prompt_version,
        "model_name": run.model_name,
        "total_cases": run.total_cases,
        "passed_cases": run.passed_cases,
        "task_completion_rate": run.task_completion_rate,
        "tool_selection_accuracy": run.tool_selection_accuracy,
        "financial_correctness": run.financial_correctness,
        "groundedness_score": run.groundedness_score,
        "approval_compliance_rate": run.approval_compliance_rate,
        "avg_latency_ms": run.avg_latency_ms,
        "p95_latency_ms": run.p95_latency_ms,
        "created_at": run.created_at,
        "cases": [
            {
                "case_id": cr.case_id,
                "category": cr.category,
                "prompt": cr.prompt_text,
                "expected_intent": cr.expected_intent,
                "predicted_intent": cr.predicted_intent,
                "expected_tools": cr.expected_tools,
                "used_tools": cr.used_tools,
                "passed": cr.passed,
                "financial_correct": cr.financial_correct,
                "groundedness_score": cr.groundedness_score,
                "latency_ms": cr.latency_ms,
                "judge_reasoning": cr.judge_reasoning,
            }
            for cr in case_results
        ],
    }
