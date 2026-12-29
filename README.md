<div align="center">

# FinVoice 2.0

### Finance operations that can reconcile, investigate, explain, and ask for approval.

</div>

## The project in brief

FinVoice is a full-stack agentic finance platform for reconciling financial records, investigating exceptions, retrieving policy context, and routing high-impact decisions for human review.

**FinVoice 1.0** established the agentic finance assistant, specialist agents, policy RAG, invoice OCR and matching, approvals, and voice foundations. **FinVoice 2.0** adds a dedicated multi-source reconciliation engine with candidate generation, deterministic validation, collision handling, canonical accounting, exception investigation, and reproducible evaluation.

The core boundary remains: AI can assist with interpretation, but accounting correctness, permissions, and approvals stay enforceable in code.

---

## Full technical documentation

**FinVoice** is a production-grade, full-stack Agentic AI financial operations platform built with **LangGraph**, **FastAPI**, **Next.js 16**, **FAISS + BM25 Hybrid RAG**, **OCR 3-Way Reconciliation**, **LiveKit Voice AI**, **Human-in-the-Loop (HITL) Approvals**, and an automated **60-Scenario Evaluation Suite**.

---

## Unified Architecture

```mermaid
flowchart TB
    User["User (Web UI / Text / Voice)"] --> Frontend["Next.js 16 Warm-Neutral Fintech UI"]
    Frontend -->|"REST / SSE / LiveKit"| API["FastAPI Backend + JWT RBAC"]

    API --> Supervisor["LangGraph Supervisor Agent"]
    Supervisor --> Agents["6 Specialist Agents (Research, Finance, Invoice, Compliance, Comm, Evaluator)"]
    Agents --> Tools["22 Permissioned Tools + RBAC"]

    API --> ReconService["Reconciliation Service Layer"]
    Tools --> ReconService

    ReconService --> Pipeline["Reconciliation Engine (backend/app/reconciliation/)"]
    Pipeline --> Stages["Normalization -> Multi-Signal Blocking -> Exact -> RapidFuzz -> AI Verification -> Deterministic Validator -> Collision Controller -> Exception Investigator -> Canonical Accountant"]

    Pipeline --> DB[("PostgreSQL / SQLite + Alembic Migrations")]
    Tools --> DB
    Tools --> RAG["FAISS + BM25 Hybrid RAG + Redis"]
```

---

## Key Capabilities

### Preserved FinVoice 1.0 Capabilities
- **Supervisor-based LangGraph Architecture**: Parallel fan-out, conditional routing, `MemorySaver` checkpointing, and bounded Evaluator verification (`max_retries = 2`).
- **Invoice OCR & 3-Way Matching**: PyMuPDF + RapidOCR extraction, vendor matching, RapidFuzz duplicate detection, and PO/GRN 3-way reconciliation.
- **Hybrid RAG & Versioned Policies**: BM25 + FAISS `IndexFlatIP` + Reciprocal Rank Fusion + Cross-Encoder reranking with prompt-injection sanitization.
- **HITL Approvals & 4-Role RBAC**: SHA-256 payload-bound approvals, expiration, idempotency, and `viewer < finance_analyst < finance_manager < admin` enforcement.
- **Voice AI**: LiveKit room/token lifecycle, Whisper STT/TTS adapters, and Indian/USD financial speech formatting.

### New FinVoice 2.0 Reconciliation Capabilities
- **Multi-Source Ingestion & Normalization (`app/reconciliation/ingestion.py`, `normalization.py`)**: Reconciles General Ledger, Bank Statements, and Supplier Invoices from CSV uploads (with schema validation & preview) or live database records. Normalizes dates, ISO-4217 currencies, `Decimal` amounts, legal suffixes, and canonical vendor entities.
- **Multi-Signal Candidate Generation (`app/reconciliation/matching.py`)**: Reference blocking, Canonical Entity blocking, and Proximity blocking with miss-reason tracking.
- **Exact + Configurable Fuzzy Scoring**: Deterministic exact matching first; RapidFuzz scoring with configurable weights (`0.40` name, `0.40` amount, `0.20` date) loaded from `backend/configs/reconciliation.yaml`.
- **Confidence Routing & Advisory AI Verification (`app/reconciliation/verification.py`)**: High (`>= 0.85`), Mid (`[0.50, 0.85)` -> AI verification), Low (`< 0.50` -> exception). Live mode uses FinVoice's `LLMProviderService` and never silently substitutes a mock success on provider failure.
- **Deterministic Financial Validation (`app/reconciliation/validation.py`)**: Authoritative `Decimal` arithmetic checks for currency consistency, absolute/relative amount tolerances, date tolerances, duplicate clones, and same-source guards. AI can never override a failed validation.
- **Collision Resolution (`app/reconciliation/controller.py`)**: Global proposal ranking with explicit `SUPERSEDED` decisions and full winning/losing metadata—no proposal is silently discarded.
- **Canonical Accounting (`app/reconciliation/accounting.py`)**: Union-Find grouping prevents double-counting ($1,000 across Ledger + Bank + Invoice = $1,000 canonical value, not $3,000).
- **Exception Management & Ground-Truth Evaluation (`app/reconciliation/investigation.py`, `evaluation.py`, `synthetic.py`)**: Actionable escalation queue (`NO_CANDIDATE`, `AMBIGUOUS`, `LOW_CONFIDENCE`, `LIKELY_DUPLICATE`, `VALIDATION_FAILED`, `SUPERSEDED`) and seed-based synthetic benchmark evaluation (Precision, Recall, F1, Candidate Recall, Duplicate Escape Rate, Critical Error Rate, Silent Drop Count).

---

## Database Schema & Migrations

Alembic migration `20261222_0002_reconciliation_engine.py` adds:
- `reconciliation_runs`
- `reconciliation_source_records`
- `canonical_transactions`
- `reconciliation_decisions`
- `reconciliation_exceptions`
- `reconciliation_ai_verifications`
- `reconciliation_audit_events`
- `reconciliation_eval_runs`

Run migrations:
```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
```

---

## Reconciliation API Endpoints

All endpoints require JWT authentication; write/resolve operations enforce RBAC (`finance_analyst`, `finance_manager`, `admin`).

- `POST /api/reconciliation/validate-csv` — Validate CSV schema and preview rows (`LEDGER`, `BANK`, `INVOICE`)
- `POST /api/reconciliation/run-csv` — Run multi-source reconciliation from uploaded CSVs (supports `idempotent=true`)
- `POST /api/reconciliation/run-database` — Run reconciliation against live FinVoice database records
- `POST /api/reconciliation/evaluate` — Run reproducible seed-based synthetic ground-truth benchmark
- `GET /api/reconciliation/runs` — List reconciliation runs
- `GET /api/reconciliation/runs/{run_id}` — Detailed run view (canonical transactions, superseded proposals, exceptions, AI verifications, audit events)
- `GET /api/reconciliation/runs/{run_id}/report` — Download CSV reconciliation report
- `GET /api/reconciliation/transactions` & `GET /api/reconciliation/transactions/{tx_id}` — Canonical transaction explorer & lineage
- `GET /api/reconciliation/exceptions` & `POST /api/reconciliation/exceptions/{exception_id}/resolve` — Filter & resolve exceptions with audit rationale
- `GET /api/reconciliation/analytics` — Separate live operational metrics and offline ground-truth benchmarks
- `GET /api/analytics/audit-logs`, `GET /api/analytics/purchase-orders`, `GET /api/analytics/goods-receipts` — Operational & control center views

---

## Environment Variables

Configure `.env` (see `.env.example`):
- `DATABASE_URL` — PostgreSQL (production) or SQLite (`sqlite:///./finvoice_dev.db` for local dev)
- `SECRET_KEY` — JWT signing secret (min 16 chars)
- `PRIMARY_LLM_PROVIDER` — `openai` | `gemini` | `local`
- `OPENAI_API_KEY`, `GOOGLE_API_KEY` — Optional live LLM keys
- `REDIS_URL` — Redis cache/rate-limit URL
- Reconciliation thresholds & weights are configured in `backend/configs/reconciliation.yaml`.

---

## Local Development, Docker & Testing

### Backend (Local)
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### Frontend (Local)
```powershell
cd frontend
npm install
npm run dev
```

### Docker Compose
```bash
docker compose -f infra/docker-compose.yml up --build
```

### Cloud Deployment (Neon + Cloudflare R2 + Render + Vercel)
- **Database**: Neon PostgreSQL (`DATABASE_URL` pooled + `DATABASE_URL_UNPOOLED` for Alembic)
- **Object Storage**: Cloudflare R2 (`STORAGE_PROVIDER=r2`, private bucket for invoices, policies & FAISS index)
- **Backend**: Render Docker Web Service (`render.yaml`, `/ready` healthcheck, `alembic upgrade head` pre-deploy)
- **Frontend**: Vercel (`frontend/` root directory, `NEXT_PUBLIC_API_URL`)

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md), [docs/ENVIRONMENT_VARIABLES.md](docs/ENVIRONMENT_VARIABLES.md), and [docs/PRODUCTION_READINESS_REPORT.md](docs/PRODUCTION_READINESS_REPORT.md) for exact setup steps.

### Automated Tests & Frontend Checks
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest app/tests/ -v

cd ..\frontend
npm run lint
npm run build
```
