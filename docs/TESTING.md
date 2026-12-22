# FinVoice 2.0 Testing & Evaluation Guide

## Backend Tests

Run the full backend suite (existing FinVoice phases + multi-source reconciliation + production hardening):

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest app/tests/ -v
```

### Coverage Areas
- `test_phase1_foundation.py`: Auth, JWT, RBAC, health checks, database foundation
- `test_phase2_tools.py`: Typed permissioned tool registry & RBAC boundaries
- `test_phase3_agents.py`: LangGraph supervisor, parallel fan-out, prompt-injection blocking
- `test_phase4_rag.py`: Hybrid RAG (BM25 + FAISS + RRF + reranking)
- `test_phase5_ocr.py`: OCR PDF extraction & 3-way PO/GRN matching
- `test_phase6_approvals.py`: SHA-256 payload-bound HITL approvals, expiry, tamper protection
- `test_phase10_evaluation.py`: 60-scenario LLM agent evaluation benchmark
- `test_reconciliation_engine.py`: Normalization, indexed blocking, exact/fuzzy scoring, AI error safety, collision/`SUPERSEDED` handling, double-counting prevention, duplicate clones, CSV validation, synthetic ground-truth benchmark, REST APIs, and assistant tools
- `test_production_hardening.py`: Small-amount high-percentage mismatch, dual tolerance failures, zero-value & sign mismatch, malformed/missing YAML, invalid thresholds/weights/providers, loading config from another cwd, production `Settings` guardrails, `/health` & `/ready` endpoints, indexed blocking scale test

## Frontend Checks

```powershell
cd frontend
npm run lint
npm run build
```

## Evaluation Methodology
- **Live Operational Metrics** on `/analytics` reflect actual persisted reconciliation runs (source value, canonical value, match stages, latency, AI cost).
- **Offline Ground-Truth Benchmarks** use `SyntheticDataGenerator(seed=42)` and are explicitly tagged `is_synthetic_benchmark: true`. They measure Precision, Recall, F1, Candidate Recall, Duplicate Escape Rate, Critical Error Rate, and Silent Drop Count.
