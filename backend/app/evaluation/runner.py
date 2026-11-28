"""Evaluation runner — executes benchmark scenarios through the FinVoice workflow and scores them."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.agents.graph import run_finvoice_workflow
from app.core.logging import get_logger
from app.database.models import EvaluationCaseResult, EvaluationRun
from app.evaluation.benchmark_dataset import BENCHMARK_DATASET, BenchmarkCase
from app.evaluation.evaluators import EvaluationScores, run_all_evaluators

logger = get_logger(__name__)


def run_evaluation(
    db: Session,
    *,
    name: str = "default_benchmark",
    prompt_version: str = "v1.0",
    model_name: str = "local_fallback",
    case_ids: list[str] | None = None,
    categories: list[str] | None = None,
    max_cases: int | None = None,
    user_id: str = "user-admin-001",
    user_role: str = "admin",
) -> dict[str, Any]:
    """Run selected benchmark scenarios, score them, and persist results."""
    cases: list[BenchmarkCase] = list(BENCHMARK_DATASET)
    if case_ids:
        cases = [c for c in cases if c["case_id"] in set(case_ids)]
    if categories:
        cat_set = set(categories)
        cases = [c for c in cases if c["category"] in cat_set]
    if max_cases:
        cases = cases[:max_cases]

    if not cases:
        return {"error": "No matching benchmark cases found."}

    eval_run = EvaluationRun(
        name=name,
        prompt_version=prompt_version,
        model_name=model_name,
        total_cases=len(cases),
        passed_cases=0,
        task_completion_rate=0.0,
        tool_selection_accuracy=0.0,
        financial_correctness=0.0,
        groundedness_score=0.0,
        unsupported_claim_rate=0.0,
        approval_compliance_rate=0.0,
        avg_latency_ms=0.0,
        p95_latency_ms=0.0,
        total_tokens=0,
        estimated_cost_usd=0.0,
        summary_json={},
    )
    db.add(eval_run)
    db.flush()
    run_id = eval_run.id

    case_results: list[dict[str, Any]] = []
    latencies: list[float] = []
    total_overall = 0.0
    total_intent = 0.0
    total_tools = 0.0
    total_financial = 0.0
    total_approval = 0.0
    total_grounded = 0.0
    completed_count = 0
    passed_count = 0
    error_count = 0

    for case in cases:
        logger.info("Evaluating case %s: %s", case["case_id"], case["prompt"][:60])
        started = time.perf_counter()
        try:
            workflow_result = run_finvoice_workflow(
                db,
                user_id=user_id,
                user_role=user_role,
                user_request=case["prompt"],
                conversation_id="eval",
            )
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            latencies.append(latency_ms)

            scores: EvaluationScores = run_all_evaluators(case, workflow_result)
            overall = scores.overall_score()
            passed = overall >= 0.5 and scores.financial_correctness >= 0.8 and scores.approval_compliance >= 0.8

            if passed:
                passed_count += 1
            total_overall += overall
            total_intent += scores.intent_match
            total_tools += scores.tool_selection
            total_financial += scores.financial_correctness
            total_approval += scores.approval_compliance
            total_grounded += scores.groundedness
            completed_count += 1

            used_tools = [
                entry.get("tool_name", "")
                for entry in workflow_result.get("tool_execution_logs", [])
                if isinstance(entry, dict) and entry.get("tool_name")
            ]

            case_row = EvaluationCaseResult(
                run_id=run_id,
                case_id=case["case_id"],
                category=case["category"],
                prompt_text=case["prompt"],
                expected_intent=case["expected_intent"],
                predicted_intent=str(workflow_result.get("detected_intent", "")),
                expected_tools=list(case["expected_tools"]),
                used_tools=used_tools,
                passed=passed,
                financial_correct=scores.financial_correctness >= 0.8,
                groundedness_score=scores.groundedness,
                judge_reasoning=scores.llm_judge_reasoning or f"overall={overall}; errors={scores.errors}",
                latency_ms=latency_ms,
                tokens_used=0,
            )
            db.add(case_row)

            case_results.append({
                "case_id": case["case_id"],
                "category": case["category"],
                "prompt": case["prompt"],
                "passed": passed,
                "scores": scores.to_dict(),
                "latency_ms": latency_ms,
                "detected_intent": workflow_result.get("detected_intent"),
                "response_preview": str(workflow_result.get("final_response", ""))[:200],
            })

        except Exception as exc:
            error_count += 1
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            latencies.append(latency_ms)
            logger.exception("Case %s failed: %s", case["case_id"], exc)
            case_results.append({
                "case_id": case["case_id"],
                "category": case["category"],
                "prompt": case["prompt"],
                "passed": False,
                "error": str(exc),
                "latency_ms": latency_ms,
            })
            db.add(
                EvaluationCaseResult(
                    run_id=run_id,
                    case_id=case["case_id"],
                    category=case["category"],
                    prompt_text=case["prompt"],
                    expected_intent=case["expected_intent"],
                    predicted_intent="error",
                    expected_tools=list(case["expected_tools"]),
                    used_tools=[],
                    passed=False,
                    financial_correct=False,
                    groundedness_score=0.0,
                    judge_reasoning=str(exc)[:500],
                    latency_ms=latency_ms,
                    tokens_used=0,
                )
            )

    n = max(completed_count, 1)
    sorted_lat = sorted(latencies) if latencies else [0.0]
    p95_idx = min(len(sorted_lat) - 1, int(len(sorted_lat) * 0.95))

    eval_run.passed_cases = passed_count
    eval_run.task_completion_rate = round(completed_count / len(cases), 4)
    eval_run.tool_selection_accuracy = round(total_tools / n, 4)
    eval_run.financial_correctness = round(total_financial / n, 4)
    eval_run.groundedness_score = round(total_grounded / n, 4)
    eval_run.unsupported_claim_rate = round(max(0.0, 1.0 - (total_grounded / n)), 4)
    eval_run.approval_compliance_rate = round(total_approval / n, 4)
    eval_run.avg_latency_ms = round(sum(sorted_lat) / len(sorted_lat), 2)
    eval_run.p95_latency_ms = round(sorted_lat[p95_idx], 2)
    eval_run.summary_json = {
        "completed": completed_count,
        "errors": error_count,
        "mean_intent_match": round(total_intent / n, 4),
        "mean_overall": round(total_overall / n, 4),
    }
    db.flush()
    db.commit()

    return {
        "run_id": run_id,
        "name": name,
        "prompt_version": prompt_version,
        "model_name": model_name,
        "total_cases": len(cases),
        "passed_cases": passed_count,
        "completed": completed_count,
        "errors": error_count,
        "metrics": {
            "task_completion_rate": eval_run.task_completion_rate,
            "mean_intent_match": round(total_intent / n, 4),
            "mean_tool_selection": eval_run.tool_selection_accuracy,
            "financial_correctness": eval_run.financial_correctness,
            "approval_compliance_rate": eval_run.approval_compliance_rate,
            "groundedness": eval_run.groundedness_score,
            "mean_overall": round(total_overall / n, 4),
            "avg_latency_ms": eval_run.avg_latency_ms,
            "p95_latency_ms": eval_run.p95_latency_ms,
        },
        "cases": case_results,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
