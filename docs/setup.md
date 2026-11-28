# FinVoice — Setup & Deployment Guide

## Prerequisites

- **Python** 3.11+
- **Node.js** 20+ (22+ recommended) and npm
- **Docker** & **Docker Compose** (for containerized PostgreSQL, Redis, LiveKit, backend, and frontend)

## 1. Environment Configuration

Copy `.env.example` to `.env` at the repository root and configure your keys:

```bash
cp .env.example .env
```

Key environment variables:
- `DATABASE_URL`: PostgreSQL connection string (falls back to SQLite `sqlite:///./finvoice.db` in local dev if omitted or overridden)
- `REDIS_URL`: Redis connection string (`redis://localhost:6379/0`; falls back to in-memory cache in dev)
- `OPENAI_API_KEY` / `GOOGLE_API_KEY`: Optional LLM provider keys (FinVoice falls back to deterministic local orchestration when absent)
- `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`: Optional LiveKit voice server credentials (falls back to WebSocket/Web Speech mode when absent)
- `JWT_SECRET_KEY`: Secret key for signing JWT access tokens

## 2. Local Backend Setup

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

On startup in `development` mode, FinVoice automatically creates database tables and seeds:
- 4 RBAC users (`admin@finvoice.ai`, `manager@finvoice.ai`, `analyst@finvoice.ai`, `viewer@finvoice.ai`)
- 22 vendors (INR & USD)
- 108 invoices (including overdue, partially paid, confirmed duplicates, near-duplicates, and reconciliation edge cases)
- 55 purchase orders and goods receipts
- Default financial policy documents indexed into FAISS + BM25

## 3. Local Frontend Setup

```powershell
cd frontend
npm install
# Create .env.local with:
# NEXT_PUBLIC_API_URL=http://localhost:8000
# NEXT_PUBLIC_LIVEKIT_URL=ws://localhost:7880
npm run dev
```

Open http://localhost:3000 in your browser.

## 4. Docker Compose Deployment

Run the entire stack (PostgreSQL, Redis, LiveKit, FastAPI Backend, Next.js Frontend):

```bash
docker compose -f infra/docker-compose.yml up --build
```

## 5. Running Tests

```powershell
cd backend
.venv\Scripts\python.exe -m pytest app/tests/ -v
```
