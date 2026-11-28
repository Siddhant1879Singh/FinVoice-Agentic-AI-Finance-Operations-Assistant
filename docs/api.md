# FinVoice — REST & Streaming API Reference

Base URL: `http://localhost:8000` (Swagger UI available at `/docs`).

All protected endpoints require `Authorization: Bearer <jwt_token>`.

## Authentication (`/api/auth`)
- `POST /api/auth/register` — Register a new user account
- `POST /api/auth/login` — Authenticate and receive a JWT access token
- `POST /api/auth/logout` — Revoke current JWT token
- `GET /api/auth/me` — Retrieve authenticated user profile & role

## Assistant & Voice (`/api/assistant`)
- `POST /api/assistant/chat` — Run the LangGraph multi-agent workflow (supports SSE streaming)
- `GET /api/assistant/conversations` — List user conversations
- `GET /api/assistant/conversations/{conversation_id}` — Fetch message history and agent execution timeline
- `POST /api/assistant/voice/session` — Create a LiveKit voice room & JWT (or WebSocket fallback)

## Invoices (`/api/invoices`)
- `GET /api/invoices` — Paginated invoice list with search, status, currency, vendor, and `min_days_overdue` filters
- `GET /api/invoices/{invoice_id}` — Detailed invoice view including line items, payments, and reconciliation records
- `POST /api/invoices/upload` — Upload PDF/image invoice for OCR extraction, vendor matching, duplicate check, and auto-reconciliation
- `POST /api/invoices/{invoice_id}/reconcile` — Trigger deterministic 3-way reconciliation (Invoice ↔ PO ↔ GRN)

## Vendors (`/api/vendors`)
- `GET /api/vendors` — Paginated vendor directory
- `GET /api/vendors/{vendor_id}` — Vendor profile with deterministic outstanding & overdue exposure

## Payments & Approvals (`/api/payments`, `/api/approvals`)
- `GET /api/payments` — List payment records
- `POST /api/payments/{invoice_id}/request-approval` — Submit an invoice payment for HITL approval
- `GET /api/approvals` — List pending/processed approval requests
- `POST /api/approvals/{id}/approve` — Approve and atomically execute (Finance Manager / Admin only)
- `POST /api/approvals/{id}/reject` — Reject a pending approval request

## Policies & RAG (`/api/policies`)
- `GET /api/policies` — List indexed policy documents
- `POST /api/policies/upload` — Upload and index a new policy document
- `GET /api/policies/search` — Hybrid BM25 + FAISS + Cross-Encoder search

## Analytics, Observability & Evaluation (`/api/analytics`, `/api/evaluation`)
- `GET /api/analytics/overview` — KPI summary, vendor exposure, status distribution
- `GET /api/analytics/payments` — Monthly payment trends
- `GET /api/analytics/invoices` — Aging buckets & reconciliation breakdown
- `GET /api/analytics/vendors` — Top vendor spend breakdown
- `GET /api/analytics/observability` — Agent & tool execution traces and recent evaluations
- `POST /api/evaluation/run` — Execute benchmark evaluation suite (Admin only)
- `GET /api/evaluation/runs` — List evaluation runs
- `GET /api/evaluation/runs/{run_id}` — Detailed per-case evaluation metrics
