# FinVoice — Agentic AI Finance Employee

**FinVoice** is a production-grade, full-stack Agentic AI financial operations platform built with **LangGraph**, **FastAPI**, **Next.js 16**, **FAISS + BM25 Hybrid RAG**, **OCR 3-Way Reconciliation**, **LiveKit Voice AI**, **Human-in-the-Loop (HITL) Approvals**, and an automated **60-Scenario Evaluation Suite**.

---

GrowthX OffCampus
N37SRS

## Architecture

```mermaid
flowchart TB
    User["User (Text / Real-Time Voice)"] --> Frontend["Next.js 16 + TypeScript + Tailwind + Recharts"]
    Frontend -->|"REST / SSE / LiveKit"| API["FastAPI Backend + JWT RBAC"]
    API --> Supervisor["LangGraph Supervisor Agent"]

    Supervisor --> Research["Research Agent (SQL + Hybrid RAG)"]
    Supervisor --> Finance["Finance Analysis Agent (Decimal Math)"]
    Supervisor --> Invoice["Invoice Intelligence Agent (OCR + 3-Way Match)"]
    Supervisor --> Compliance["Compliance Agent (Deterministic Policy Engine)"]
    Supervisor --> Comm["Communication Agent (Approval-Gated Email)"]
    Supervisor --> Eval["Evaluator Agent (Bounded Groundedness Loop)"]

    Research & Finance & Invoice & Compliance & Comm --> Tools["Typed Tool Registry (17 Tools + RBAC)"]
    Tools --> Data[("PostgreSQL / SQLite + Redis + FAISS Index")]
    Compliance & Comm --> HITL["HITL Approval Queue (SHA-256 Payload Bound)"]
```

---

## Key Capabilities

- **Multi-Agent Orchestration (`backend/app/agents/`)**: Typed `FinVoiceState`, parallel fan-out (Research + Finance), conditional routing, `MemorySaver` checkpointing, and bounded Evaluator verification (`max_retries = 2`).
- **Deterministic Financial Arithmetic (`Decimal`)**: Balances, overdue aging, duplicate detection (`rapidfuzz`), and 3-way PO/GRN/Invoice reconciliation are computed in Python `Decimal` — never delegated to an LLM.
- **Hybrid RAG (`backend/app/rag/`)**: BM25 lexical search + FAISS `IndexFlatIP` dense vectors + Reciprocal Rank Fusion + Cross-Encoder reranking, with prompt-injection sanitization at ingestion and query time.
- **Invoice OCR & 3-Way Match (`backend/app/ocr/`)**: PyMuPDF digital PDF extraction + RapidOCR fallback for scanned images, automatic vendor matching, duplicate checks, and PO/GRN reconciliation.
- **Real-Time Voice AI (`backend/app/voice/`)**: LiveKit room/token lifecycle, OpenAI Whisper STT & TTS adapters (with WebSocket/Web Speech fallback), financial speech formatting (Indian Lakh/Crore & USD), and VAD interruption handling.
- **Human-in-the-Loop Approvals (`backend/app/services/approval_service.py`)**: SHA-256 payload hashing, expiry enforcement, idempotency keys, and RBAC (`viewer < finance_analyst < finance_manager < admin`).
- **60-Scenario Evaluation Framework (`backend/app/evaluation/`)**: Automated benchmark runner scoring intent, tool selection, `Decimal` correctness, approval compliance, and groundedness, persisted to the database.

---

## Quick Start

See [docs/setup.md](docs/setup.md) for full instructions, [docs/api.md](docs/api.md) for API endpoints, and [docs/evaluation.md](docs/evaluation.md) for benchmark details.

### 1. Run Backend Locally
```powershell
cd backend
.venv\Scripts\activate
uvicorn app.main:app --reload --port 8000
```

### 2. Run Frontend Locally
```powershell
cd frontend
npm run dev
```

### 3. Run Full Stack with Docker Compose
```bash
docker compose -f infra/docker-compose.yml up --build
```

### 4. Run Automated Tests
```powershell
cd backend
.venv\Scripts\python.exe -m pytest app/tests/ -v
```
