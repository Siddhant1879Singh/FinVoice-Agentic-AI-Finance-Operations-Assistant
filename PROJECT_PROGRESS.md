# FinVoice — Project Progress

| Phase | Scope | Status | Notes |
|---|---|---|---|
| Phase 1 | Core Foundation, DB Schema, Auth, RBAC, Seed | Completed | 22 vendors, 108 invoices, 55 POs, 4 RBAC roles |
| Phase 2 | Typed Tool Registry & Deterministic Financial Tools | Completed | 17 tools, `Decimal` math, 3-way match, rapidfuzz duplicates |
| Phase 3 | LangGraph Multi-Agent Orchestration | Completed | Supervisor + 6 specialized agents, parallel fan-out, checkpointing |
| Phase 4 | Hybrid RAG (FAISS + BM25 + RRF + Reranker) | Completed | Policy versioning, injection sanitization |
| Phase 5 | Invoice OCR & Document Intelligence | Completed | PyMuPDF + RapidOCR + auto-reconciliation |
| Phase 6 | HITL Approvals & Simulated Payment/Email Providers | Completed | SHA-256 payload binding, expiry, idempotency |
| Phase 7 | FastAPI Router Integration | Completed | All 11 routers registered in `app/main.py` |
| Phase 8 | Voice AI (LiveKit, STT/TTS, Speech Formatter, VAD) | Completed | `/api/assistant/voice/session` + INR/USD speech formatter |
| Phase 9 | LLM Evaluation Framework | Completed | 60 benchmark scenarios, deterministic evaluators, DB persistence |
| Phase 10 | Next.js 16 Frontend | Completed | Dashboard, Assistant/Voice, Invoices, Vendors, Approvals, Analytics, Observability, Settings |
| Phase 11 | Docker Compose & Documentation | Completed | `infra/docker-compose.yml`, Dockerfiles, `README.md`, `docs/` |
