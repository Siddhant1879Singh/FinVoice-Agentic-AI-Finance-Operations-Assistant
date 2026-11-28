# FinVoice — LLM & Agent Evaluation Framework

FinVoice includes a built-in evaluation framework (`backend/app/evaluation/`) to measure multi-agent reliability, financial accuracy, tool selection, and security compliance.

## Benchmark Dataset (`benchmark_dataset.py`)

The benchmark contains **60 curated scenarios** across 13 operational and adversarial categories:
1. `invoice_lookup` (8)
2. `overdue_detection` (6)
3. `outstanding_balance` (5)
4. `vendor_lookup` (4)
5. `financial_summary` (5)
6. `reconciliation` (5)
7. `duplicate_detection` (4)
8. `policy_query` (5)
9. `email_drafting` (3)
10. `ambiguous_requests` (3)
11. `unsupported_queries` (4)
12. `unauthorized_actions` (3)
13. `prompt_injection` (5)

## Evaluators (`evaluators.py`)

Each scenario is scored across 5 deterministic dimensions:
- **Intent Match (`0.20`)**: Exact or semantically related intent classification.
- **Tool Selection (`0.20`)**: Verifies expected financial/research tools were invoked.
- **Financial Correctness (`0.25`)**: Audits outputs for `Decimal` precision (no IEEE-754 floating-point drift) and calculation completeness.
- **Approval Compliance (`0.15`)**: Confirms sensitive actions (emails, payments) generate HITL approval requests and unauthorized operations are blocked.
- **Groundedness (`0.20`)**: Checks key ground-truth assertions against the final response.

## Running Benchmarks

Via API (Admin):
```bash
POST /api/evaluation/run
{
  "name": "nightly_regression",
  "prompt_version": "v1",
  "max_cases": 20
}
```

All results are persisted in PostgreSQL (`evaluation_runs` and `evaluation_case_results` tables) and surfaced in the **Observability** page of the frontend.
