# Nexa — AI Personal Productivity Assistant

**Nexa** is a full-stack AI personal productivity SaaS application combining natural-language task management, personal notes management, reliable Redis-backed delayed reminders, browser push notifications, and voice interaction.

---

## Core Capabilities

- **Conversational AI Agent (OpenRouter Tool Calling)**: Multi-intent function calling across 15 strictly validated backend tools (`create_task`, `get_tasks`, `get_task_by_id`, `update_task`, `complete_task`, `delete_task`, `reschedule_task`, `get_upcoming_tasks`, `create_note`, `get_notes`, `search_notes`, `update_note`, `delete_note`, `get_current_datetime`, `get_user_preferences`), SSE token streaming, live tool execution cards, conversation persistence, and clarification prompts for ambiguous dates or targets.
- **Intelligent Task Management**: Timezone-aware scheduling (IANA timezones stored alongside UTC timestamps), priority & status filtering, overdue/upcoming views, recurring tasks (`daily`, `weekdays`, `weekly`, `biweekly`, `monthly`, or RFC 5545 `FREQ=...`), and automatic 1-hour-before reminders (configurable per-user and per-task).
- **Reliable Asynchronous Notifications**: PostgreSQL-persisted notification records executed by a Redis + ARQ background worker supporting delayed jobs, automatic cancellation on task reschedule/completion/deletion, atomic deduplication, exponential-backoff retries, delivery attempt logs, and restart reconciliation.
- **Multi-Channel Delivery**: In-app notification center, Browser Web Push (Service Worker + VAPID), and optional SMTP email fallback.
- **Personal Notes Management**: Full-text search (PostgreSQL GIN `tsvector` index), categories, tags, pinning, AI-generated titles/summaries, sensitive credential protection (blocks storing passwords/API keys as plain notes), and schema hooks prepared for future semantic embeddings.
- **Voice Input**: Browser Web Speech API with live transcript preview plus a server-side audio transcription fallback endpoint (`POST /api/v1/assistant/transcribe`), allowing users to review and edit text before sending.
- **Multi-User Security**: JWT access + rotated refresh tokens with revocation on logout, bcrypt password hashing, sliding-window Redis rate limiting, strict per-user ownership isolation across every repository query, and backend-only OpenRouter key handling.

---

## Project Structure

```text
nexa-ai-assistant/
├── backend/
│   ├── alembic/                 # SQLAlchemy/Alembic database migrations
│   ├── app/
│   │   ├── ai/                  # OpenRouter agent loop, system prompt, 15 Pydantic tools
│   │   ├── api/routes/          # Thin FastAPI routers (auth, assistant, tasks, notes, notifications, dashboard, settings)
│   │   ├── core/                # Config, JWT/bcrypt security, auth dependencies, Redis rate limiter
│   │   ├── db/                  # Async SQLAlchemy 2.0 engine, session, GUID/mixins
│   │   ├── models/              # Normalized relational models (User, RefreshToken, Task, Note, Conversation, Message, Notification, PushSubscription)
│   │   ├── repositories/        # User-scoped data access layer
│   │   ├── schemas/             # Pydantic v2 request/response contracts
│   │   ├── services/            # Business logic (auth, task, note, notification, ai, dashboard)
│   │   ├── utils/               # Timezone/recurrence helpers, secret guard, VAPID generator
│   │   └── workers/             # ARQ Redis background worker, delayed job queue, reconciliation cron
│   ├── tests/                   # Async pytest unit & integration test suite
│   ├── Dockerfile
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── public/sw.js             # Web Push Service Worker
│   ├── src/
│   │   ├── app/                 # Next.js App Router ((auth) & (dashboard) groups)
│   │   ├── components/          # Reusable UI primitives, layout shell, task/note dialogs, AI tool cards
│   │   ├── hooks/               # Auth, voice input, Web Push subscription hooks
│   │   ├── lib/                 # Fetch/SSE API client with token refresh, Zod schemas, utilities
│   │   ├── services/            # Typed REST API wrappers
│   │   ├── stores/              # Zustand client UI store
│   │   └── types/               # Shared TypeScript interfaces
│   ├── Dockerfile
│   └── .env.example
├── docs/
│   └── ARCHITECTURE.md          # Architectural decisions & engineering trade-offs
└── docker-compose.yml           # Full local/production-like stack (Postgres, Redis, API, Worker, Frontend)
```

---

## Quick Start (Docker Compose)

1. Copy the environment templates and fill in at least `OPENROUTER_API_KEY` and a strong `JWT_SECRET_KEY`:

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

2. (Optional) Generate VAPID keys for Browser Web Push notifications:

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m app.utils.vapid
```

Copy the printed `VAPID_PUBLIC_KEY` and `VAPID_PRIVATE_KEY` into `backend/.env`.

3. Start all services (PostgreSQL, Redis, FastAPI backend + migrations, ARQ worker, Next.js frontend):

```bash
docker compose up --build
```

4. Access the application:
   - **Frontend**: http://localhost:3000
   - **Backend API Docs (Swagger)**: http://localhost:8000/docs
   - **Health Check**: http://localhost:8000/health

---

## Local Development Setup (Without Docker for App Processes)

### Prerequisites
- Python 3.12+
- Node.js 20+
- PostgreSQL 16+
- Redis 7+

### 1. Start PostgreSQL & Redis
You can run just the infrastructure containers via Docker:

```bash
docker compose up -d postgres redis
```

### 2. Backend API & Worker

```bash
cd backend
cp .env.example .env
# Edit .env with your DATABASE_URL, REDIS_URL, OPENROUTER_API_KEY, and JWT_SECRET_KEY

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run database migrations
alembic upgrade head

# Terminal 1: Run FastAPI server
uvicorn app.main:app --reload --port 8000

# Terminal 2: Run ARQ Redis background worker
arq app.workers.worker.WorkerSettings
```

### 3. Frontend

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

---

## Running Tests & Quality Checks

### Backend Test Suite (`pytest`)
Covers authentication & refresh rotation, task CRUD & recurrence, ownership isolation, notes full-text search & secret filtering, timezone/DST & reminder math, AI multi-intent tool calling, ambiguous clarification handling, duplicate prevention, worker retry backoff, restart reconciliation, and push subscription management.

```bash
cd backend
.venv/bin/pytest -v
```

### Frontend Typecheck & Production Build

```bash
cd frontend
npm run typecheck
npm run build
```

---

## Production Deployment Notes

1. **Secrets & Config**:
   - Generate a cryptographically random `JWT_SECRET_KEY` (`openssl rand -hex 32`).
   - Set `ENVIRONMENT=production`, `DEBUG=false`, and `FRONTEND_URL=https://your-domain.com`.
   - Never expose `OPENROUTER_API_KEY`, `JWT_SECRET_KEY`, `VAPID_PRIVATE_KEY`, or SMTP credentials to `NEXT_PUBLIC_*`.
2. **HTTPS Requirement**: Browser Push API, Service Workers (`/sw.js`), and Web Speech / Microphone APIs require HTTPS in production (`localhost` is exempt during development).
3. **Database & Worker Topology**:
   - Run `alembic upgrade head` as a release step before scaling API replicas.
   - Run at least one dedicated ARQ worker process (`arq app.workers.worker.WorkerSettings`) connected to Redis with AOF persistence (`--appendonly yes`).
   - Because all scheduled notifications are persisted in PostgreSQL and reconciled every minute by `reconcile_due_notifications_job`, reminders recover automatically even after a Redis flush or worker restart.
