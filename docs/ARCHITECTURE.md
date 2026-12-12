# Nexa Architecture & Engineering Trade-offs

This document captures the key architectural decisions behind Nexa so engineers and reviewers can evaluate how reliability, security, AI safety, and scalability are designed.

## 1. Layered Backend Architecture

```text
FastAPI Routers (thin HTTP/SSE validation)
        │
        ▼
Service Layer (domain rules, authorization, orchestration)
  ├── AuthService
  ├── TaskService ──────► NotificationService ──► ARQ / Redis Queue
  ├── NoteService                                     │
  ├── AIService ──► NexaAgent ──► ToolExecutor        ▼
  └── DashboardService                          ARQ Worker Process
        │                                       (Push / Email / In-App / Cron)
        ▼
Repository Layer (strictly user_id-scoped SQLAlchemy 2.0 queries)
        │
        ▼
PostgreSQL 16 (source of truth)
```

- **Why thin routers + services + repositories?** Both REST endpoints and AI tool calls execute the exact same service layer (`TaskService`, `NoteService`, `NotificationService`). That eliminates duplicated business rules (e.g., reminder cancellation, recurring task spawning, sensitive-note filtering) and guarantees AI operations obey identical authorization and validation constraints.

## 2. AI Agent & Tool-Calling Safety

- **Zero Direct DB Access for LLM**: The LLM never writes SQL or sees cross-user records. It proposes structured JSON tool calls against schemas derived directly from Pydantic v2 models (`app/ai/tools/schemas.py`).
- **Strict Validation & Grounded Feedback**: Every tool call passes through `ToolExecutor.execute()`, which validates arguments with Pydantic, enforces `user_id == authenticated_user.id`, and returns a structured `{success, result, error}` payload back to the model. The system prompt explicitly forbids claiming success without a confirmed `success: true` tool result.
- **Multi-Intent Support**: The OpenRouter tool loop allows the model to invoke multiple tools in parallel or across iterations (up to `ai_max_tool_iterations`), enabling single-message multi-intent commands such as scheduling a meeting and saving a client note simultaneously.
- **Streaming Architecture**: `POST /api/v1/assistant/chat` supports `stream: true` over Server-Sent Events (`event: conversation | tool_start | tool_result | token | done | error`), giving immediate visual feedback while tools execute and while the final natural-language answer streams.

## 3. Reliable Notification Infrastructure (PostgreSQL + Redis/ARQ)

- **Why PostgreSQL + ARQ instead of in-memory timers or Redis-only queues?**
  - In-memory timers (`asyncio.sleep`, APScheduler in-process) lose scheduled reminders on deployments and duplicate reminders across multi-worker API deployments.
  - Redis-only delayed jobs risk job loss if Redis restarts without persistence.
  - Nexa persists every scheduled notification in PostgreSQL **before** enqueuing the delayed ARQ job (`_defer_until=scheduled_for`).
- **Deduplication**:
  - `idempotency_key` (`task:{task_id}:due:{due_epoch}:offset:{offset_minutes}`) prevents duplicate reminder records when creating/retrying task updates.
  - Delivery workers perform an atomic SQL `UPDATE notifications SET status='processing' WHERE id=:id AND status='scheduled'`. Only the single worker that claims 1 row proceeds to deliver; concurrent workers or reconciliation sweeps safely skip.
- **Cancellation & Rescheduling**: Updating a task's due time, completing it, or deleting it marks pending DB notifications `cancelled` and aborts the corresponding ARQ job by deterministic `job_id`.
- **Restart Recovery**: On worker startup and every 60 seconds via ARQ cron, `reconcile_due_notifications_job` scans PostgreSQL for due `scheduled` notifications and processes them, ensuring zero silent drops across restarts.
- **Retry with Exponential Backoff**: Transient push/email delivery errors log to `delivery_attempts`, increment `retry_count`, and re-enqueue with exponential backoff (`30s * 2^(retry-1)`) until `max_retries` is reached, at which point status transitions to `failed`.

## 4. Timezone & Date Handling

- All database timestamps (`due_at`, `scheduled_for`, `created_at`, `updated_at`, `completed_at`) are stored in **UTC**.
- Each user stores their canonical **IANA timezone** (`users.timezone`, e.g., `America/New_York`), and each task retains the local `due_date`, `due_time`, and `timezone` it was scheduled in.
- Using Python's standard `zoneinfo` + `tzdata`, DST transitions are resolved accurately when computing `due_at` and dashboard day boundaries (`local_day_bounds_utc`).

## 5. Notes Search & Future Semantic Search Readiness

- **Initial Implementation**: PostgreSQL GIN full-text search index (`to_tsvector('english', title || content || summary)`) paired with `plainto_tsquery` + `ILIKE` substring matching for partial-word responsiveness.
- **Future Semantic Search**: The `notes` table already includes `embedding_model` and `embedding_updated_at` columns so adding `pgvector` embeddings and an async ARQ embedding worker requires only an additive migration without restructuring the Notes API or domain model.
- **Credential Guard**: `detect_sensitive_credentials()` inspects titles, contents, and summaries for common API key prefixes, private key blocks, and explicit password assignments, preventing accidental storage of secrets in plain-text notes.

## 6. Frontend State Management Strategy

- **TanStack Query** owns all server state (`dashboard`, `tasks`, `notes`, `notifications`, `conversations`, `settings`, `auth/me`) with targeted cache invalidations whenever mutations or AI tool executions succeed.
- **Zustand** is intentionally limited to ephemeral cross-component UI state (`mobileNavOpen`, `quickTaskOpen`, `quickNoteOpen`, `pendingAssistantPrompt`).
- **Voice Isolation**: Speech recognition (Web Speech API + MediaRecorder fallback to `/api/v1/assistant/transcribe`) is encapsulated in `useVoiceInput`, depositing editable text into the chat composer rather than bypassing user review or coupling audio handling to AI/task logic.
