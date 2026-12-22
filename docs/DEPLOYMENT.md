# FinVoice 2.0 Deployment Guide (Neon + Cloudflare R2 + Render + Vercel)

Target stack (zero AWS dependency, zero unnecessary paid services):
- **Database**: Neon PostgreSQL
- **Object Storage**: Cloudflare R2 (S3-compatible private bucket)
- **Backend**: Render Docker Web Service (`backend/Dockerfile`)
- **Frontend**: Vercel (`frontend/` root directory)
- **Cache**: Redis optional (built-in thread-safe in-memory fallback)
- **LLM / Voice**: OpenAI API + optional LiveKit Cloud (browser Web Speech fallback built in)

---

## A. Neon PostgreSQL Setup

1. Create a project in [Neon](https://neon.tech) (PostgreSQL 16).
2. Open **Connection Details** and copy both URLs:
   - **Pooled connection string** (contains `-pooler`) → `DATABASE_URL`
   - **Direct / Unpooled connection string** (no `-pooler`) → `DATABASE_URL_UNPOOLED`
3. FinVoice automatically normalizes `postgres://` / `postgresql://` → `postgresql+psycopg://` (Psycopg 3) and appends `sslmode=require` for `neon.tech`.
4. `APP_ENV=production` rejects SQLite at startup and never calls `Base.metadata.create_all()`.

---

## B. Cloudflare R2 Setup (Durable File & FAISS Storage)

1. Sign in to [Cloudflare Dashboard](https://dash.cloudflare.com) → **R2 Object Storage** → **Create bucket** (e.g. `finvoice-documents`, private, no public access).
2. Go to **R2 → Manage R2 API Tokens → Create API token**:
   - Permission: **Object Read & Write** scoped to `finvoice-documents`.
   - Copy **Access Key ID**, **Secret Access Key**, and your **S3 API Endpoint** (`https://<ACCOUNT_ID>.r2.cloudflarestorage.com`).
3. Set in Render:
   - `STORAGE_PROVIDER=r2`
   - `R2_ENDPOINT_URL=https://<ACCOUNT_ID>.r2.cloudflarestorage.com`
   - `R2_BUCKET_NAME=finvoice-documents`
   - `R2_ACCESS_KEY_ID=<your-access-key-id>`
   - `R2_SECRET_ACCESS_KEY=<your-secret-access-key>`
4. All invoice uploads (`uploads/`), policy documents (`policies/`), and FAISS index files (`faiss_index/policies.faiss`, `faiss_index/policies_meta.json`) are persisted to R2 and survive Render redeploys. Authorized downloads are served via `GET /api/invoices/{invoice_id}/document`.

---

## C. Render Backend Setup (Docker Web Service)

1. Push your repository to GitHub.
2. In Render: **New → Blueprint** (select `render.yaml`) or **New → Web Service**:
   - **Runtime**: Docker
   - **Root Directory**: `backend`
   - **Dockerfile Path**: `./Dockerfile`
   - **Pre-Deploy Command**: `alembic upgrade head`
   - **Start Command**: `sh -c "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"`
   - **Health Check Path**: `/ready`
3. Configure environment variables (see `docs/ENVIRONMENT_VARIABLES.md` for full list):
   - `APP_ENV=production`, `DEBUG=false`, `SECRET_KEY` (32+ chars)
   - `DATABASE_URL`, `DATABASE_URL_UNPOOLED`
   - `STORAGE_PROVIDER=r2`, `R2_ENDPOINT_URL`, `R2_BUCKET_NAME`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`
   - `CORS_ORIGINS=https://<your-vercel-domain>.vercel.app`
   - `OPENAI_API_KEY` (optional for mock reconciliation, required for live LLM/Whisper/TTS)

### Cost & Resource Sizing
- `render.yaml` uses **`plan: free`** so you can deploy without paying upfront.
- **Render Free Tier limitations**:
  - **512 MB RAM**: PyTorch + `sentence-transformers` + `cross-encoder` + `rapidocr-onnxruntime` can approach or exceed 512 MB RAM under concurrent OCR/RAG requests. For steady production traffic with OCR + dense embeddings, upgrade to **Starter / Standard (1–2 GB+ RAM)**.
  - **Auto-sleep**: Free instances spin down after 15 minutes of inactivity (30–60s cold start on the next request).
  - **Monthly hours**: 750 free instance hours/month; ephemeral local disk (mitigated by Cloudflare R2).

---

## D. Vercel Frontend Setup

1. In Vercel: **Add New Project** → import GitHub repo.
2. Set **Root Directory** to `frontend` (`frontend/vercel.json` is pre-configured).
3. Add Environment Variable:
   - `NEXT_PUBLIC_API_URL=https://<your-render-backend>.onrender.com` (no trailing slash)
4. Deploy. Never put `SECRET_KEY`, `DATABASE_URL`, `OPENAI_API_KEY`, or `R2_*` in Vercel.

---

## E. Connect Frontend & Backend

1. Copy your live Vercel URL (`https://<your-app>.vercel.app`).
2. Set `CORS_ORIGINS=https://<your-app>.vercel.app` in Render and redeploy/restart the backend.

---

## F. Post-Deployment Verification & Troubleshooting

```bash
curl -s https://<render-backend>/health
curl -s https://<render-backend>/ready
```
- `/ready` verifies **both** Neon PostgreSQL (`SELECT 1`) and Cloudflare R2 (`head_bucket`).
- **403 / CORS errors in browser**: Ensure `CORS_ORIGINS` matches the exact `https://` Vercel origin with no trailing slash.
- **503 on `/ready`**: Check `DATABASE_URL` SSL (`?sslmode=require`) or R2 credentials.
- **Missing demo users in production**: Production does not auto-seed; register via `/register` or run `python -m app.database.seed` once in Render Shell.
