# FinVoice 2.0 Deployment Guide (Neon + Render + Vercel)

Target architecture:
- **Database**: Neon PostgreSQL (managed serverless Postgres with SSL)
- **Backend**: Render Docker Web Service (`backend/Dockerfile`)
- **Frontend**: Vercel (`frontend/` root directory)
- **Cache**: Redis optional for initial deployment (built-in thread-safe in-memory fallback)
- **LLM**: OpenAI API (`OPENAI_API_KEY`)
- **Voice**: LiveKit Cloud optional (browser Web Speech API fallback built in)

---

## 1. Neon PostgreSQL Setup

1. Create a project in [Neon](https://neon.tech) (PostgreSQL 16).
2. Copy **both** connection strings from the Neon Dashboard → **Connection Details**:
   - **Pooled connection string** (hostname contains `-pooler`) → set as `DATABASE_URL`
   - **Direct / Unpooled connection string** (no `-pooler`) → set as `DATABASE_URL_UNPOOLED`
3. Format notes:
   - `postgres://` or `postgresql://` are automatically normalized to `postgresql+psycopg://` (Psycopg 3) by `app/core/config.py`.
   - `sslmode=require` is automatically appended for `neon.tech` hosts if omitted.
   - `APP_ENV=production` rejects SQLite (`sqlite:///...`) at startup—never silently falling back to local files.

---

## 2. Render Backend Setup (Docker Web Service)

You can deploy via **Render Blueprint** (`render.yaml` at repo root) or manually in the Render Dashboard:

### Dashboard Settings
- **Service Type**: Web Service
- **Runtime**: Docker
- **Root Directory**: `backend`
- **Dockerfile Path**: `./Dockerfile`
- **Pre-Deploy Command**: `alembic upgrade head`
- **Start Command**: `sh -c "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"`
- **Health Check Path**: `/ready`

### Render Environment Variables
| Variable | Required | Value / Notes |
| --- | --- | --- |
| `APP_ENV` | **Yes** | `production` |
| `DEBUG` | **Yes** | `false` |
| `SECRET_KEY` | **Yes** | Strong random 32+ char hex string (auto-generated in `render.yaml`) |
| `DATABASE_URL` | **Yes** | Neon **pooled** connection string |
| `DATABASE_URL_UNPOOLED` | Recommended | Neon **direct** connection string (used by `alembic upgrade head`) |
| `CORS_ORIGINS` | **Yes** | Exact Vercel origin, e.g. `https://finvoice.vercel.app` (never `*`) |
| `PRIMARY_LLM_PROVIDER` | Optional | `openai` (or `gemini` / `local`) |
| `OPENAI_API_KEY` | Optional | Required for live OpenAI agent/verification/Whisper/TTS features |
| `OPENAI_MODEL` | Optional | `gpt-4o-mini` |
| `REDIS_URL` | Optional | Leave unset for initial deployment (uses in-memory fallback) |
| `LIVEKIT_URL` | Optional | LiveKit Cloud `wss://...` URL |
| `LIVEKIT_API_KEY` | Optional | LiveKit Cloud API key |
| `LIVEKIT_API_SECRET` | Optional | LiveKit Cloud API secret |

> **Note on seeding**: In `APP_ENV=production`, `app/main.py` does **not** run `Base.metadata.create_all` or auto-seed demo data. Run `alembic upgrade head` (via `preDeployCommand`) and, if you want initial demo users/vendors, run `python -m app.database.seed` manually once.

---

## 3. Vercel Frontend Setup

### Dashboard Settings
- **Framework Preset**: Next.js (configured in `frontend/vercel.json`)
- **Root Directory**: `frontend`
- **Install Command**: `npm ci`
- **Build Command**: `npm run build`
- **Output Directory**: `.next`

### Vercel Environment Variables
| Variable | Required | Value / Notes |
| --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | **Yes** | Your Render backend URL, e.g. `https://finvoice-backend.onrender.com` (no trailing slash) |
| `NEXT_PUBLIC_LIVEKIT_URL` | Optional | LiveKit Cloud `wss://...` URL (if using LiveKit Cloud) |

> **Security**: Never place `SECRET_KEY`, `DATABASE_URL`, `OPENAI_API_KEY`, or `LIVEKIT_API_SECRET` in Vercel `NEXT_PUBLIC_*` variables.

---

## 4. Persistence & Ephemeral Storage Audit

Render's container filesystem is **ephemeral** (wiped on every redeploy or restart).

| Data / Artifact | Where Stored | Survives Render Redeploy? |
| --- | --- | --- |
| Invoices, Vendors, POs, GRNs, Payments, Approvals, Users, Audit Logs | Neon PostgreSQL | **Yes** |
| Reconciliation Runs, Source Records, Canonical Transactions, Exceptions, Eval Runs | Neon PostgreSQL | **Yes** |
| Downloaded Reconciliation CSV Reports | Streamed directly from DB (`GET /api/reconciliation/runs/{id}/report`) | **Yes** (generated on demand) |
| Uploaded Invoice PDFs / Images (`UPLOAD_DIR`) | Local disk `./storage/uploads` | **No** (lost on redeploy unless Render Persistent Disk is mounted at `/app/storage`) |
| Uploaded Policy Docs (`POLICY_DIR`) | Local disk `./storage/policies` (chunks & metadata are in Postgres) | **No** (raw files lost on redeploy without Persistent Disk) |
| FAISS Vector Index (`VECTOR_INDEX_DIR`) | Local disk `./storage/faiss_index` | **No** (rebuilt from `policy_chunks` or re-indexed on redeploy without Persistent Disk) |

**Recommendation**: Attach a Render Persistent Disk mounted at `/app/storage` if you need uploaded invoice PDFs and FAISS index files to persist across redeploys.

---

## 5. Redis Optionality & Limitations

Redis is **optional** for initial deployment (`backend/app/core/redis_client.py`):
- When `REDIS_URL` is blank or unreachable, FinVoice automatically uses a thread-safe in-memory fallback.
- **Limitations without Redis**:
  - Rate-limit counters (`check_rate_limit`) and JWT logout revocations (`revoke_token`) are per-instance in memory and reset on container restart.
  - Background Celery workers (if enabled later) require a Redis broker; currently all API workflows run synchronously/async within FastAPI.

---

## 6. Deployment Order & Smoke Tests

1. **Provision Neon**: Create DB, copy pooled (`DATABASE_URL`) and direct (`DATABASE_URL_UNPOOLED`) URLs.
2. **Deploy Backend on Render**: Connect GitHub repo, set env vars, deploy. Verify `preDeployCommand` (`alembic upgrade head`) succeeds.
3. **Deploy Frontend on Vercel**: Connect GitHub repo (`frontend` root), set `NEXT_PUBLIC_API_URL` to the Render URL, deploy.
4. **Update Render `CORS_ORIGINS`**: Set to your exact Vercel URL (`https://<app>.vercel.app`) and redeploy/restart backend if needed.
5. **Post-Deployment Smoke Tests**:
   ```bash
   # Liveness & DB readiness
   curl -s https://<render-backend>/health
   curl -s https://<render-backend>/ready

   # Register or login & verify authenticated API
   curl -s -X POST https://<render-backend>/api/auth/register \
     -H "Content-Type: application/json" \
     -d '{"name":"Admin","email":"admin@company.com","password":"StrongPassword123!"}'
   ```
   Then open `https://<vercel-frontend>/login`, sign in, run **Live DB Reconciliation** on `/reconciliation`, and verify `/transactions`, `/exceptions`, and `/analytics`.
