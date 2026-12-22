# FinVoice 2.0 Production Readiness Report

## Architecture Summary
- **Frontend**: Next.js 16 (App Router, warm-neutral fintech UI) deployed on **Vercel** (`frontend/`).
- **Backend**: FastAPI + LangGraph (6 specialist agents, 22 permissioned tools) + Multi-Source Reconciliation Engine deployed on **Render** (`backend/Dockerfile`).
- **Database**: **Neon PostgreSQL** via SQLAlchemy 2.0 + Psycopg 3 (`DATABASE_URL` pooled runtime, `DATABASE_URL_UNPOOLED` for Alembic migrations).
- **Durable Storage**: **Cloudflare R2** S3-compatible private bucket (`backend/app/services/storage.py`) for invoice uploads, policy documents, and FAISS index persistence, with `LocalStorageProvider` for local dev/tests.
- **Cache**: Optional Redis with thread-safe in-memory fallback (`backend/app/core/redis_client.py`).

## Key Hardening Implemented
1. **Zero Production Ephemeral Storage Trap**: `APP_ENV=production` requires `STORAGE_PROVIDER=r2` with full R2 credentials (unless `ALLOW_EPHEMERAL_STORAGE=true` is explicitly set).
2. **Zero Production SQLite Fallback**: `APP_ENV=production` rejects `sqlite:///` URLs, default `SECRET_KEY`, and wildcard `CORS_ORIGINS=*`.
3. **Authorized Document Downloads**: `GET /api/invoices/{invoice_id}/document` serves stored PDFs/images via JWT-authenticated RBAC.
4. **FAISS + Postgres Durability**: FAISS indexes persist to R2 and automatically rebuild from `PolicyChunk` rows in PostgreSQL if missing.
5. **Readiness Probe**: `GET /ready` checks both PostgreSQL connectivity and Storage provider health.
