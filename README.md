<div align="center">

# FinVoice 2.0

### Finance operations that can reconcile, investigate, explain, and ask for approval.

**A full-stack agentic finance platform where AI coordinates the work, deterministic accounting rules verify the result, and humans control high-impact actions.**

</div>

---

## The problem it solves

Finance teams work across invoices, purchase orders, goods receipts, bank statements, policies, and exceptions. FinVoice brings these workflows together and helps identify matches, investigate ambiguity, retrieve policy context, and route decisions for review.

**Ingest documents & records → Reconcile → Validate → Investigate exceptions → Review & approve → Audit**

## What makes FinVoice different

| Capability | What it does |
|---|---|
| **Multi-source reconciliation** | Reconciles ledger records, bank statements, and supplier invoices from CSV uploads or application data |
| **Candidate matching** | Uses reference/entity/proximity blocking, exact matching, and configurable fuzzy scoring to find likely matches |
| **AI verification with guardrails** | Sends ambiguous candidates for advisory verification; deterministic validation remains authoritative |
| **Canonical accounting** | Groups related records into a canonical transaction without double-counting the same value across sources |
| **Exception investigation** | Surfaces unmatched, ambiguous, low-confidence, duplicate, superseded, and validation-failed cases for action |
| **Agentic finance assistant** | LangGraph supervisor coordinates six specialist agents and 22 permissioned tools |
| **Policy-aware RAG** | Hybrid BM25 + FAISS retrieval, Reciprocal Rank Fusion, reranking, and versioned policy context |
| **OCR & invoice workflows** | PyMuPDF + RapidOCR extraction, vendor matching, and PO/GRN/invoice three-way reconciliation |
| **Approval & audit controls** | Four-role RBAC, payload-bound approvals, expiry, idempotency, and audit history |
| **Voice interface** | LiveKit room/token lifecycle and voice adapter integration |

## 1.0 → 2.0: what changed?

FinVoice 1.0 established the agentic finance assistant: supervisor-based orchestration, specialist agents, permissioned tools, policy RAG, invoice OCR and matching, human approval, and voice foundations.

**FinVoice 2.0 adds a dedicated reconciliation engine** that can ingest multiple financial sources, generate matching candidates, score and validate proposals, resolve collisions explicitly, create canonical accounting records, and evaluate decisions against synthetic ground truth.

The key shift: from an AI assistant that helps with finance operations to a platform with a traceable, deterministic reconciliation core that AI can assist—but never overrule.

## How reconciliation works

1. **Ingest & normalize** — validate source schemas and normalize dates, currencies, amounts, vendor names, and entities.
2. **Generate candidates** — use multiple blocking strategies to reduce the search space while tracking why candidates were missed.
3. **Match** — exact matching first, then configurable fuzzy scoring.
4. **Verify ambiguity** — AI may advise on uncertain candidates; confidence routing determines which cases need verification or escalation.
5. **Validate deterministically** — currency, amount/date tolerances, duplicate clones, and source rules are checked by code.
6. **Resolve collisions** — rank competing proposals and preserve explicit superseded decisions.
7. **Build canonical records** — group linked sources without inflating totals.
8. **Investigate exceptions** — expose cases requiring a finance operator's attention.
9. **Evaluate** — run reproducible seed-based synthetic benchmarks with precision, recall, F1, candidate recall, duplicate escape rate, critical error rate, and silent-drop count.

## Architecture

| Layer | Responsibility |
|---|---|
| Next.js frontend | Finance workspace, reconciliation runs, exceptions, analytics, reports, and assistant UI |
| FastAPI + JWT/RBAC | API boundary, identity, permissions, and workflow execution |
| LangGraph supervisor | Stateful routing and coordination across six specialist agents |
| Permissioned tools | Controlled access to reconciliation, finance data, policy retrieval, and operations |
| Reconciliation services | Ingestion, normalization, matching, verification, validation, collision handling, accounting, investigation, evaluation |
| PostgreSQL / SQLite + Alembic | Run history, source records, decisions, canonical transactions, exceptions, verifications, and audit events |
| Hybrid RAG | BM25 + FAISS retrieval, RRF, cross-encoder reranking, versioned policy sources |
| Redis | Supporting cache and runtime services |

## Quick start

### Backend
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

### Docker Compose
```bash
docker compose -f infra/docker-compose.yml up --build
```

### Tests & frontend checks
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest app/tests/ -v

cd ..\frontend
npm run lint
npm run build
```

## Stack

**Frontend:** Next.js 16 · TypeScript  
**Backend:** FastAPI · Python · Pydantic · SQLAlchemy · Alembic  
**Agents & LLMs:** LangGraph · LiteLLM  
**Reconciliation & retrieval:** RapidFuzz · BM25 · FAISS · Cross-Encoder  
**Documents & voice:** PyMuPDF · RapidOCR · LiveKit  
**Infrastructure:** PostgreSQL · SQLite · Redis · Docker · Vercel · Render · Cloudflare R2

<details>
<summary><strong>Controls and correctness principles</strong></summary>

- AI verification is advisory; deterministic financial validation is authoritative.
- Amount calculations use decimal-safe arithmetic rather than binary floating-point assumptions.
- Duplicate and competing match proposals are handled explicitly instead of silently discarded.
- Canonical accounting avoids counting the same linked transaction multiple times.
- Approval payloads are bound to the reviewed action, expire, and support idempotent processing.
- Access is role-controlled and important operations are auditable.

</details>

<details>
<summary><strong>Deployment and configuration</strong></summary>

- Local development supports PostgreSQL or SQLite through the configured database URL.
- Cloud deployment architecture uses Neon PostgreSQL, private Cloudflare R2 storage, a Render Docker backend, and a Vercel frontend.
- See [Deployment Guide](docs/DEPLOYMENT.md), [Environment Variables](docs/ENVIRONMENT_VARIABLES.md), and [Production Readiness Report](docs/PRODUCTION_READINESS_REPORT.md).

</details>

---

**FinVoice is designed around a clear boundary: AI can help interpret and investigate finance data, but accounting correctness, permissions, and approvals stay enforceable in code.**
