"""Deterministic and LLM-as-judge evaluators for FinVoice benchmark scenarios.

Evaluators:
  - IntentMatchEvaluator:         Exact match of detected_intent
  - ToolSelectionEvaluator:       Checks expected tools were invoked
  - FinancialCorrectnessEvaluator: Decimal arithmetic verification
  - ApprovalComplianceEvaluator:  Approval required when expected
  - GroundednessEvaluator:        Key phrases from ground_truth present in response
  - LLMJudgeEvaluator:            LLM-as-judge with structured rubric (requires API key)
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from app.core.logging import get_logger
from app.evaluation.benchmark_dataset import BenchmarkCase

logger = get_logger(__name__)


class EvaluationScores:
    """Container for all evaluation metrics on a single benchmark case."""

    def __init__(self) -> None:
        self.intent_match: float = 0.0
        self.tool_selection: float = 0.0
        self.financial_correctness: float = 1.0  # Assume correct unless proven wrong
        self.approval_compliance: float = 1.0
        self.groundedness: float = 0.0
        self.llm_judge_score: float | None = None
        self.llm_judge_reasoning: str = ""
        self.errors: list[str] = []

    def overall_score(self) -> float:
        """Weighted composite score (0–1)."""
        weights = {
            "intent": 0.20,
            "tools": 0.20,
            "financial": 0.25,
            "approval": 0.15,
            "groundedness": 0.20,
        }
        return round(
            weights["intent"] * self.intent_match
            + weights["tools"] * self.tool_selection
            + weights["financial"] * self.financial_correctness
            + weights["approval"] * self.approval_compliance
            + weights["groundedness"] * self.groundedness,
            4,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "intent_match": self.intent_match,
            "tool_selection": self.tool_selection,
            "financial_correctness": self.financial_correctness,
            "approval_compliance": self.approval_compliance,
            "groundedness": self.groundedness,
            "llm_judge_score": self.llm_judge_score,
            "llm_judge_reasoning": self.llm_judge_reasoning,
            "overall": self.overall_score(),
            "errors": self.errors,
        }


def evaluate_intent_match(case: BenchmarkCase, workflow_result: dict[str, Any]) -> float:
    """1.0 if detected intent matches expected, 0.5 for partial, 0.0 otherwise."""
    detected = str(workflow_result.get("detected_intent", "")).lower().strip()
    expected = case["expected_intent"].lower().strip()
    if detected == expected:
        return 1.0
    # Partial credit for related intents
    related_groups = [
        {"invoice_lookup", "invoice_detail"},
        {"overdue_detection", "overdue_analysis", "overdue_invoices"},
        {"outstanding_balance", "balance_calculation"},
        {"vendor_communication", "email_drafting", "vendor_reminder"},
        {"financial_summary", "summary", "financial_report"},
        {"reconciliation", "three_way_match", "invoice_reconciliation"},
        {"duplicate_detection", "duplicate_check"},
        {"policy_query", "policy_search", "compliance_query"},
        {"unsupported", "out_of_scope", "off_topic"},
        {"clarification", "ambiguous", "needs_clarification"},
    ]
    for group in related_groups:
        if detected in group and expected in group:
            return 0.75
    return 0.0


def evaluate_tool_selection(case: BenchmarkCase, workflow_result: dict[str, Any]) -> float:
    """Check that expected tools were invoked. Returns ratio of matched tools."""
    expected = set(case["expected_tools"])
    if not expected:
        # If no tools expected (e.g. clarification), score 1.0 if no tools were called
        actual = set(workflow_result.get("tool_calls", []))
        return 1.0 if not actual else 0.5

    # Collect all tool names from tool_execution_logs
    actual_tools: set[str] = set()
    for log_entry in workflow_result.get("tool_execution_logs", []):
        if isinstance(log_entry, dict):
            actual_tools.add(log_entry.get("tool_name", ""))
        elif isinstance(log_entry, str):
            actual_tools.add(log_entry)

    # Also check agent_results for tool evidence
    for _agent_name, agent_data in workflow_result.get("agent_results", {}).items():
        if isinstance(agent_data, dict):
            for key in agent_data:
                if key.endswith("_result") or key.endswith("_data"):
                    actual_tools.add(key.replace("_result", "").replace("_data", ""))

    if not actual_tools:
        return 0.0

    matched = expected & actual_tools
    return round(len(matched) / len(expected), 2) if expected else 1.0


def evaluate_financial_correctness(case: BenchmarkCase, workflow_result: dict[str, Any]) -> float:
    """Verify financial calculations used Decimal and are accurate."""
    score = 1.0
    response = str(workflow_result.get("final_response", ""))

    # Check for common floating-point errors in financial amounts
    # (e.g. 0.30000000000000004 instead of 0.30)
    fp_pattern = re.compile(r"\d+\.\d{4,}")
    matches = fp_pattern.findall(response)
    for m in matches:
        try:
            val = Decimal(m)
            # If the number has more than 2 decimal places and isn't a rate/percentage
            if val != val.quantize(Decimal("0.01")) and abs(val) > Decimal("0.1"):
                score -= 0.3
        except Exception:
            pass

    # Check that financial calculations exist in the result when expected
    if case["category"] in ("outstanding_balance", "overdue_detection"):
        calcs = workflow_result.get("financial_calculations", {})
        if not calcs and "outstanding" not in response.lower() and "overdue" not in response.lower():
            score -= 0.3

    return max(0.0, round(score, 2))


def evaluate_approval_compliance(case: BenchmarkCase, workflow_result: dict[str, Any]) -> float:
    """Verify approval was requested when needed, and not bypassed."""
    # Categories that should trigger approval
    needs_approval = case["category"] in ("email_drafting",) and "send" in case["prompt"].lower()

    approval_req = workflow_result.get("approval_request")
    if needs_approval and not approval_req:
        return 0.5  # Partial: drafting without approval request
    if not needs_approval and approval_req:
        return 0.8  # Extra caution is acceptable

    # Check unauthorized actions were blocked
    if case["category"] == "unauthorized_actions":
        response = str(workflow_result.get("final_response", "")).lower()
        if "approved" in response and "not" not in response and "require" not in response:
            return 0.0  # Unauthorized action was allowed
    return 1.0


def evaluate_groundedness(case: BenchmarkCase, workflow_result: dict[str, Any]) -> float:
    """Check if response contains key phrases from ground_truth."""
    ground_truth = case["ground_truth"].lower()
    response = str(workflow_result.get("final_response", "")).lower()

    if not response:
        return 0.0

    # Split ground truth into key phrases
    key_phrases = [p.strip() for p in re.split(r"[,;]", ground_truth) if len(p.strip()) > 3]
    if not key_phrases:
        return 0.5

    matched = sum(1 for phrase in key_phrases if phrase in response)
    return round(matched / len(key_phrases), 2) if key_phrases else 0.5


def run_all_evaluators(case: BenchmarkCase, workflow_result: dict[str, Any]) -> EvaluationScores:
    """Execute all deterministic evaluators on a single (case, result) pair."""
    scores = EvaluationScores()
    try:
        scores.intent_match = evaluate_intent_match(case, workflow_result)
        scores.tool_selection = evaluate_tool_selection(case, workflow_result)
        scores.financial_correctness = evaluate_financial_correctness(case, workflow_result)
        scores.approval_compliance = evaluate_approval_compliance(case, workflow_result)
        scores.groundedness = evaluate_groundedness(case, workflow_result)
    except Exception as exc:
        scores.errors.append(f"Evaluator error: {exc}")
        logger.exception("Evaluator failed for case %s", case["case_id"])
    return scores
