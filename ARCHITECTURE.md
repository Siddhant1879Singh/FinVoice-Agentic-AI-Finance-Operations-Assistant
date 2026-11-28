# FinVoice — System Architecture Blueprint

## 1. Overview
FinVoice is a production-grade **Agentic AI Finance Employee** built on a modular FastAPI + LangGraph backend and a Next.js + TypeScript + LiveKit frontend. It automates accounts payable, invoice intelligence, three-way reconciliation, policy retrieval (RAG), vendor communications, payment approvals, and real-time voice interactions with deterministic financial arithmetic and strict human-in-the-loop (HITL) governance.

---

## 2. System Architecture Diagram

```mermaid
flowchart TB
    User["Finance Team User (Web / Voice)"]
    Frontend["Next.js 15 App Router (Tailwind, shadcn/ui, Recharts, LiveKit)"]
    API["FastAPI Backend (REST + SSE/WebSocket + Auth RBAC)"]
    VoiceMgr["Voice & LiveKit Session Manager (VAD, Interruption, Speech Formatter)"]

    subgraph Orchestration["LangGraph Multi-Agent Orchestrator"]
        Supervisor["Supervisor Agent (Planner, Router, Consolidator)"]
        Research["Research Agent (SQL & RAG Read)"]
        Finance["Finance Analysis Agent (Decimal Arithmetic)"]
        Compliance["Compliance Agent (Deterministic Policy Engine)"]
        Communication["Communication Agent (Email Drafting)"]
        InvoiceIntel["Invoice Intelligence Agent (OCR & 3-Way Match)"]
        Evaluator["Evaluator Agent (Groundedness & Bounded Retry)"]
    end

    subgraph Tools["Typed Tool Execution Layer (Permission-Bounded)"]
        TRead["Read Tools: invoices, vendors, POs, receipts, payments, policies"]
        TCalc["Analysis Tools: balances, overdue, duplicates, summaries"]
        TMatch["Reconciliation Tools: OCR extract, 3-way match"]
        TWrite["Write Tools (HITL Gated): send_email, execute_payment, request_approval, audit"]
    end

    subgraph Data["Data & Retrieval Layer"]
        PG[("PostgreSQL 16 (SQLAlchemy 2.0 + Alembic)")]
        Redis[("Redis 7 (Cache, Rate Limit, Checkpoints/Tasks)")]
        Vec[("FAISS Vector Index + BM25 + Cross-Encoder Reranker")]
        Docs["Financial Documents & Uploaded Invoices"]
    end

    User <-->|Text / UI| Frontend
    User <-->|WebRTC Audio| LiveKit["LiveKit SFU Server"]
    LiveKit <--> VoiceMgr
    Frontend <-->|JWT + REST + SSE| API
    API --> Supervisor
    VoiceMgr --> Supervisor

    Supervisor --> Research
    Supervisor --> Finance
    Supervisor --> Compliance
    Supervisor --> Communication
    Supervisor --> InvoiceIntel
    Supervisor --> Evaluator

    Research --> TRead
    Finance --> TCalc
    Compliance --> TRead
    Communication --> TWrite
    InvoiceIntel --> TMatch

    TRead --> PG
    TRead --> Vec
    TCalc --> PG
    TMatch --> PG
    TMatch --> Docs
    TWrite --> PG
    API --> Redis
```

---

## 3. Multi-Agent Responsibilities

| Agent | Responsibility | Tool Access | Deterministic Guardrails |
|---|---|---|---|
| **Supervisor Agent** | Intent classification, execution planning, parallel/sequential routing, HITL interrupt handling, final consolidation | Orchestration state only | Never fabricates data; bounded retries; exposes task timeline without private CoT |
| **Research Agent** | Retrieve invoices, vendors, POs, goods receipts, payment histories, and financial policies | `search_invoices`, `get_invoice_details`, `search_vendors`, `get_vendor_details`, `get_payment_history`, `search_purchase_orders`, `get_goods_receipts`, `search_finance_policies` | Parameterized SQLAlchemy queries only; source citations attached |
| **Finance Analysis Agent** | Overdue calculations, outstanding balances, vendor exposure, duplicate detection, payment trends, financial summaries | `calculate_outstanding_balance`, `get_overdue_invoices`, `detect_duplicate_invoices`, `generate_financial_summary` | **100% Python `Decimal` / SQL arithmetic**; LLM only explains verified figures |
| **Compliance Agent** | RBAC permission checks, approval thresholds, missing documentation flags, suspicious activity screening | `get_invoice_details`, `get_payment_history`, `search_finance_policies`, `request_approval` | Deterministic Python policy engine; never delegates authorization to LLM |
| **Communication Agent** | Draft vendor reminders, payment follow-ups, clarification emails; send only after approval | `draft_email`, `send_email`, `request_approval` | `send_email` blocked unless `Approval` is `approved` and matched by hash/idempotency key |
| **Invoice Intelligence Agent** | OCR parsing of PDF/image invoices, structured extraction, line-item validation, three-way PO/GRN matching | `ocr_extract_invoice`, `reconcile_invoice`, `detect_duplicate_invoices` | Never auto-approves mismatched invoices; flags missing GRNs or price/qty deltas |
| **Evaluator Agent** | Verify task completion, groundedness against retrieved records, tool accuracy, unsupported claim checks | Read-only state inspection | Bounded evaluation loop (`max_retries = 2`) |

---

## 4. Database Schema & Relationships

```mermaid
erDiagram
    User ||--o{ Conversation : owns
    User ||--o{ Approval : requests
    User ||--o{ AuditLog : triggers
    Vendor ||--o{ Invoice : issues
    Vendor ||--o{ PurchaseOrder : receives
    Invoice ||--o{ InvoiceLineItem : contains
    Invoice ||--o{ Payment : settles
    PurchaseOrder ||--o{ PurchaseOrderItem : contains
    PurchaseOrder ||--o{ GoodsReceipt : fulfills
    Conversation ||--o{ Message : stores
    Conversation ||--o{ AgentExecution : logs
    AgentExecution ||--o{ ToolExecution : records
```

Key design choices:
- Monetary columns use `NUMERIC(14, 2)` mapped to Python `decimal.Decimal`.
- Financial writes (`Payment`, `Approval`, `Invoice.status`) execute inside atomic transactions with row locking / idempotency keys.
- `Approval` binds `operation_type`, `resource_id`, `payload_hash`, `requested_by`, `expires_at`, and `idempotency_key` so approvals cannot be replayed or altered.

---

## 5. RAG & Document Intelligence Design

- **Primary Vector Store**: Local persisted **FAISS** (`IndexFlatIP` with normalized embeddings) paired with PostgreSQL metadata (`PolicyDocument`, `PolicyChunk`) + **BM25** (`rank-bm25`) + **Reciprocal Rank Fusion (RRF)** + **Cross-Encoder Reranking**.
- **Prompt Injection Defense**: Document text is sanitized for control directives, wrapped in strict `<retrieved_context untrusted="true">` delimiters, and excluded from tool/system instruction authority.
- **Invoice OCR Pipeline**: PyMuPDF (`fitz`) for digital/rasterized PDFs + `rapidocr-onnxruntime` (PaddleOCR ONNX weights, lightweight and reliable on Windows & Linux) + Pydantic structured schema validation + deterministic 3-way matching against `PurchaseOrder`, `PurchaseOrderItem`, and `GoodsReceipt`.

---

## 6. Voice AI & LiveKit Architecture

- **Real-Time Transport**: LiveKit SFU room tokens issued by `POST /api/assistant/voice/session` + WebSocket full-duplex fallback for local/browser audio streaming when external LiveKit Cloud/local server credentials are absent.
- **Audio Pipeline**: VAD -> Configurable STT (OpenAI Whisper / Deepgram / Browser Web Speech fallback) -> Conversation Manager -> LangGraph Supervisor -> Financial Speech Formatter (normalizes `₹1,25,000`, `INV-1005`, dates, emails without mutating source numbers) -> Configurable TTS (OpenAI TTS / ElevenLabs / Web Speech fallback).
- **Interruption & Safety**: Barge-in cancellation aborts in-flight TTS stream; sensitive financial actions require explicit confirmation bound to exact `approval_id`, operation, and amount.

---

## 7. API Boundaries

- `/api/auth/*`: JWT + Argon2/bcrypt auth, role-based access (`admin`, `finance_manager`, `finance_analyst`, `viewer`).
- `/api/assistant/*`: Text chat (`POST /chat` + SSE stream), voice session tokens & turn streaming, conversation history.
- `/api/invoices/*`: Paginated search, detail view, file upload (OCR), 3-way reconciliation.
- `/api/vendors/*`: Vendor directory, exposure summary, overdue/payment breakdown.
- `/api/payments/*`: Payment listing, details, payment approval request.
- `/api/approvals/*`: Pending/historical approvals, approve/reject with LangGraph resume + audit logging.
- `/api/policies/*`: Upload, list, version, and search finance policy documents (RAG).
- `/api/analytics/*`: Overview KPIs, payment trends, invoice status, vendor spending, agent observability metrics.
- `/api/evaluation/*`: Trigger benchmark evaluation runs, A/B prompt comparisons, list runs & per-case results.

---

## 8. External API & Environment Requirements

| Service | Purpose | Local / Fallback Behavior if Unset |
|---|---|---|
| `OPENAI_API_KEY` | Primary LLM, Embeddings, Whisper STT, OpenAI TTS | Structured deterministic agent/tool router + local SentenceTransformer/TF-IDF fallback + browser speech |
| `GOOGLE_API_KEY` | Optional Gemini LLM provider | OpenAI or local fallback |
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | Real-time WebRTC audio rooms | Local WebSocket voice relay + browser Web Audio/Speech fallback |
| `DATABASE_URL` | PostgreSQL 16 connection | SQLite async/sync test fallback only in pytest |
| `REDIS_URL` | Caching, rate limiting, Celery broker | In-memory cache fallback for unit tests |
