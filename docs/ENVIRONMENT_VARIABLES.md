# FinVoice 2.0 Environment Variable Inventory

Every environment variable referenced in `backend/app/core/config.py` and `frontend/src/lib/api.ts`.

## Backend (Render / Local `backend/.env`)

| Variable | Required in Prod | Secret | Service | Example / Default |
| --- | --- | --- | --- | --- |
| `APP_ENV` | **Yes** | No | Render | `production` (`development` locally) |
| `DEBUG` | **Yes** | No | Render | `false` |
| `SECRET_KEY` | **Yes** | **Yes** | Render | 32+ char random hex string |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | No | Render | `120` |
| `CORS_ORIGINS` | **Yes** | No | Render | `https://finvoice.vercel.app` (never `*`) |
| `DATABASE_URL` | **Yes** | **Yes** | Render / Neon | `postgresql+psycopg://...pooler...neon.tech/neondb?sslmode=require` |
| `DATABASE_URL_UNPOOLED` | Recommended | **Yes** | Render / Neon | `postgresql+psycopg://...neon.tech/neondb?sslmode=require` |
| `DATABASE_ECHO` | No | No | Render | `false` |
| `STORAGE_PROVIDER` | **Yes** | No | Render / R2 | `r2` in prod (`local` in dev) |
| `ALLOW_EPHEMERAL_STORAGE` | No | No | Render | `false` |
| `R2_ENDPOINT_URL` | **Yes** (if `r2`) | No | Render / R2 | `https://<ACCOUNT_ID>.r2.cloudflarestorage.com` |
| `R2_BUCKET_NAME` | **Yes** (if `r2`) | No | Render / R2 | `finvoice-documents` |
| `R2_ACCESS_KEY_ID` | **Yes** (if `r2`) | **Yes** | Render / R2 | R2 S3 API Access Key ID |
| `R2_SECRET_ACCESS_KEY` | **Yes** (if `r2`) | **Yes** | Render / R2 | R2 S3 API Secret Access Key |
| `R2_PRESIGNED_URL_EXPIRY_SECONDS` | No | No | Render / R2 | `300` |
| `REDIS_URL` | No | **Yes** | Render | Leave blank for in-memory fallback |
| `RATE_LIMIT_PER_MINUTE` | No | No | Render | `120` |
| `PRIMARY_LLM_PROVIDER` | No | No | Render | `openai` (`gemini` / `local`) |
| `OPENAI_API_KEY` | Recommended | **Yes** | Render | `sk-...` |
| `OPENAI_MODEL` | No | No | Render | `gpt-4o-mini` |
| `OPENAI_EVAL_MODEL` | No | No | Render | `gpt-4o-mini` |
| `GOOGLE_API_KEY` | No | **Yes** | Render | Gemini API key |
| `GEMINI_MODEL` | No | No | Render | `gemini-2.0-flash` |
| `LLM_TEMPERATURE` | No | No | Render | `0.1` |
| `LLM_TIMEOUT_SECONDS` | No | No | Render | `45` |
| `LLM_MAX_RETRIES` | No | No | Render | `2` |
| `EMBEDDING_MODEL_NAME` | No | No | Render | `sentence-transformers/all-MiniLM-L6-v2` |
| `RERANKER_MODEL_NAME` | No | No | Render | `cross-encoder/ms-marco-MiniLM-L-6-v2` |
| `VECTOR_INDEX_DIR` | No | No | Render | `./storage/faiss_index` |
| `UPLOAD_DIR` | No | No | Render | `./storage/uploads` |
| `POLICY_DIR` | No | No | Render | `./storage/policies` |
| `MAX_UPLOAD_SIZE_MB` | No | No | Render | `15` |
| `LIVEKIT_URL` | No | No | Render | `wss://<project>.livekit.cloud` |
| `LIVEKIT_API_KEY` | No | **Yes** | Render | LiveKit Cloud key |
| `LIVEKIT_API_SECRET` | No | **Yes** | Render | LiveKit Cloud secret |
| `STT_PROVIDER` | No | No | Render | `openai` (`browser` fallback) |
| `TTS_PROVIDER` | No | No | Render | `openai` (`browser` fallback) |
| `EMAIL_PROVIDER` | No | No | Render | `simulator` |
| `PAYMENT_PROVIDER` | No | No | Render | `simulator` |
| `AUTO_APPROVE_LIMIT_INR` | No | No | Render | `0` |
| `AUTO_APPROVE_LIMIT_USD` | No | No | Render | `0` |
| `APPROVAL_EXPIRY_HOURS` | No | No | Render | `24` |

## Frontend (Vercel / `frontend/.env.local`)

| Variable | Required in Prod | Secret | Service | Example / Default |
| --- | --- | --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | **Yes** | No | Vercel | `https://finvoice-backend.onrender.com` |
| `NEXT_PUBLIC_LIVEKIT_URL` | No | No | Vercel | `wss://<project>.livekit.cloud` |
