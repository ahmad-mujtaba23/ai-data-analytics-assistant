# AI Data Analytics Assistant

## Project Vision

A scalable AI-powered analytics platform that allows users to upload datasets, automatically clean and profile them, generate reports, and query them using natural language.

The system is designed around:

* Structured Data Analytics
* SQL-based Querying
* Google Gemini API free tier (`gemini-2.5-flash` for chat/SQL; `gemini-embedding-001` for embeddings)
* Large Dataset Processing
* CI/CD Automation
* Production-Ready Deployment

---

## Core Features

- **User Management**: JWT-based authentication with refresh tokens and per-user dataset isolation.
- **Data Processing**: CSV upload (XLSX future), validation, profiling, cleaning, AI category standardisation.
- **Async File Handling**: Large files are processed in the background via Celery, with job status polling.
- **Analytics**: Dataset statistics, data quality reports, business reports, natural language SQL querying.
- **Infrastructure**: Dockerized, CI/CD, scalable storage, structured logging, and performance testing.

---

## High-Level Architecture

```
User
  ↓
React Frontend (Vercel / Netlify)
  ↓
FastAPI Backend + Celery Worker (co-located on Oracle Cloud Free VM)
  ↓
Cloudflare R2 (file uploads, exports, quarantine)
  ↓
Upstash Redis (Celery broker only — job status lives in Supabase)
  ↓
Validation → Profiling → Cleaning (global dedupe)
  ↓
DuckDB (single file on persistent block volume) + Supabase PostgreSQL (metadata & jobs)
  ↓
Gemini API (SQL generation + answer formatting + embeddings)
  ↓
SQLGlot validation → EXPLAIN cost check → DuckDB read-only execution
  ↓
Answer returned to user
```

### Deployment Constraint (Critical)

**FastAPI, Celery, and DuckDB must run on the same host in MVP.**

DuckDB is an embedded database backed by a local file (`analytics.duckdb`). If the API runs on Render and the worker runs on a separate VM, they would each have their own DuckDB file and chat queries would not see data written by the worker.

| Approach | MVP | Scale-up |
|----------|-----|----------|
| **Co-located processes** | FastAPI + Celery + DuckDB on one Oracle VM with attached block storage | Add worker replicas on VMs sharing an NFS/block volume |
| **Rejected for MVP** | API on Render + worker on Oracle | DuckDB files cannot be shared across hosts without extra infrastructure |

### Services (Docker Compose & Cloud Free Tiers)

| Service | MVP (Free) Implementation | Production (Paid) Upgrade |
|---------|---------------------------|---------------------------|
| **Frontend Hosting** | Vercel or Netlify (free tier) | Vercel Pro / Netlify Pro (~$20/mo) |
| **Backend + Worker + DuckDB** | Oracle Cloud Always-Free VM (200 GB block storage) | Dedicated VPS / AWS ECS with EFS |
| **PostgreSQL** | Supabase (500 MB free) | Supabase Pro / AWS RDS |
| **Redis** | Upstash Redis (prod) / Docker Redis (local dev) | Upstash Pro / ElastiCache |
| **DuckDB** | Single `analytics.duckdb` on VM block volume | Same file on shared NFS, or migrate to MotherDuck |
| **Gemini (LLM)** | `gemini-2.5-flash` + `gemini-embedding-001` (Google AI Studio free tier) | Paid Gemini / Vertex AI |
| **File Storage** | Cloudflare R2 (10 GB free, no egress fees) | R2 pay-as-you-go / AWS S3 |
| **CI/CD** | GitHub Actions (public repo) | GitHub Actions (private) / self-hosted runners |
| **Monitoring** | Grafana Cloud (free tier) | Datadog / self-hosted Prometheus |

---

## Technology Stack

| Layer | Technologies |
|-------|--------------|
| **Frontend** | React, TypeScript, Tailwind CSS |
| **Backend API** | Python, FastAPI, Pydantic, Python-JOSE (JWT) |
| **Databases** | Supabase (PostgreSQL) for metadata, DuckDB for analytical data |
| **AI / LLM** | LangChain, Gemini API (`gemini-2.5-flash`, `gemini-embedding-001`), SQLGlot |
| **Data Science** | Pandas, NumPy (chunk processing) |
| **Async Tasks** | Celery, Redis (local) / Upstash Redis (prod) |
| **Testing** | Pytest, Pytest-Cov, Locust |
| **Code Quality** | Black, Flake8, MyPy |
| **Observability** | structlog, Grafana Cloud |
| **Infrastructure** | Docker, Docker Compose, GitHub Actions, Oracle Cloud VM, Cloudflare R2 |

**Configuration**: All secrets via environment variables (`.env` locally, VM env / secrets manager in production). Never commit secrets.

### Structure Rationale

| Directory | Purpose |
|-----------|---------|
| `backend/app/api/v1/` | Versioned HTTP endpoints |
| `backend/app/core/` | Config, DB, security, dependencies |
| `backend/app/services/` | Domain logic — validation, cleaning, DuckDB, Gemini client |
| `backend/app/tasks/` | Celery tasks |
| `backend/migrations/` | Alembic schema migrations |
| `frontend/src/` | Feature-based React components |
| `infrastructure/` | Docker Compose and deployment scripts |
| `.github/workflows/` | CI/CD pipelines |

### Deployment Mapping

| Component | Location | MVP Host |
|-----------|----------|----------|
| **FastAPI** | `backend/app/main.py` | Oracle VM (port 8000) |
| **Celery Worker** | `backend/app/tasks/worker.py` | Same Oracle VM |
| **DuckDB** | `backend/app/services/storage.py` → `/data/duckdb/analytics.duckdb` | Oracle block volume |
| **React Frontend** | `frontend/` | Vercel / Netlify |
| **Alembic Migrations** | `backend/migrations/` | Run once on deploy |

---

## Gemini Integration (Single AI Provider)

All AI calls go through **Google AI Studio** (Gemini API free tier). No local LLM (Ollama), OpenRouter, or OpenAI in any environment.

| Use Case | Model | When Called |
|----------|-------|-------------|
| SQL generation | `gemini-2.5-flash` | Each chat question (max 2 retries) |
| Answer formatting | `gemini-2.5-flash` | After SQL execution |
| Category standardisation | `gemini-2.5-flash` | During cleaning (eligible columns only) |
| Column embeddings | `gemini-embedding-001` | Once at profiling time (stored in Supabase) |
| Query embedding | `gemini-embedding-001` | Each chat question (wide datasets only) |

**Client**: `backend/app/services/openrouter.py` — Gemini HTTP client with retries, timeouts, and token budgeting (filename retained per project manifest).

**Create API key**: [aistudio.google.com/apikey](https://aistudio.google.com/apikey)

**Env vars**:
```
GEMINI_API_KEY=
GEMINI_BASE_URL=https://generativelanguage.googleapis.com/v1beta
GEMINI_MODEL=gemini-2.5-flash
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
```

`GOOGLE_API_KEY` is accepted as an alias for `GEMINI_API_KEY`.

---

## File Directory Structure

> **Policy:** Every file listed below must exist in the repo. Stub/empty files are kept until their phase is implemented — do not delete them.

```
project-root/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                     # FastAPI entry point
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   └── v1/
│   │   │       ├── __init__.py         # Router aggregation
│   │   │       ├── auth.py             # register, login, refresh
│   │   │       ├── users.py            # profile, active dataset
│   │   │       ├── datasets.py         # upload, list, delete, rename
│   │   │       ├── metadata.py         # profiling + cleaning reports
│   │   │       ├── jobs.py             # job status polling
│   │   │       ├── chat.py             # NL query + conversation history
│   │   │       └── export.py           # dataset export
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── config.py               # Pydantic settings (env vars)
│   │   │   ├── database.py             # SQLAlchemy engine + session
│   │   │   ├── security.py             # JWT + password hashing
│   │   │   └── dependencies.py         # get_current_user
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── user.py
│   │   │   ├── dataset.py
│   │   │   ├── job.py
│   │   │   ├── metadata.py
│   │   │   └── conversation.py
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   ├── user.py
│   │   │   ├── dataset.py
│   │   │   ├── job.py
│   │   │   ├── chat.py
│   │   │   └── export.py
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   ├── validation.py           # Phase 1
│   │   │   ├── profiling.py            # Phase 3
│   │   │   ├── cleaning.py             # Phase 3
│   │   │   ├── storage.py              # DuckDB file + table management
│   │   │   ├── openrouter.py           # Gemini API client (filename retained)
│   │   │   ├── embedding.py            # Column selection (Phase 3/4)
│   │   │   ├── sql_generator.py        # LangChain + Gemini (Phase 4)
│   │   │   └── sql_validator.py        # SQLGlot + EXPLAIN (Phase 4)
│   │   ├── tasks/
│   │   │   ├── __init__.py
│   │   │   ├── worker.py               # Celery app (Phase 1)
│   │   │   ├── process_upload.py       # Upload pipeline (Phase 1)
│   │   │   └── export_dataset.py       # Async export (Phase 6)
│   │   └── utils/
│   │       ├── __init__.py
│   │       ├── logger.py               # structlog configuration
│   │       ├── r2_client.py            # Cloudflare R2 client
│   │       └── metrics.py              # Prometheus metrics (Phase 7)
│   ├── migrations/
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/
│   │       └── 001_initial_schema.py
│   ├── tests/
│   │   ├── __init__.py
│   │   ├── conftest.py
│   │   ├── unit/
│   │   │   ├── test_security.py
│   │   │   ├── test_health.py
│   │   │   ├── test_validation.py      # Phase 1
│   │   │   ├── test_cleaning.py        # Phase 3
│   │   │   ├── test_profiling.py       # Phase 3
│   │   │   └── test_sql_validator.py   # Phase 4
│   │   ├── integration/
│   │   │   ├── test_upload_flow.py     # Phase 1
│   │   │   ├── test_chat_flow.py       # Phase 4
│   │   │   └── test_export_flow.py     # Phase 6
│   │   └── performance/
│   │       └── locustfile.py           # Phase 7
│   ├── alembic.ini
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── .env.example
│   └── pyproject.toml
├── frontend/
│   ├── public/
│   │   └── index.html
│   ├── src/
│   │   ├── App.tsx
│   │   ├── index.tsx
│   │   ├── components/
│   │   │   ├── Upload/
│   │   │   │   ├── UploadWidget.tsx
│   │   │   │   └── JobStatus.tsx
│   │   │   ├── Chat/
│   │   │   │   ├── ChatInterface.tsx
│   │   │   │   └── MessageBubble.tsx
│   │   │   ├── Dashboard/
│   │   │   │   ├── DatasetList.tsx
│   │   │   │   └── ProfilingReport.tsx
│   │   │   └── Common/
│   │   │       ├── Navbar.tsx
│   │   │       └── LoadingSpinner.tsx
│   │   ├── pages/
│   │   │   ├── Login.tsx
│   │   │   ├── Register.tsx
│   │   │   ├── Dashboard.tsx
│   │   │   └── DatasetView.tsx
│   │   ├── hooks/
│   │   │   ├── useAuth.ts
│   │   │   └── useJobPolling.ts
│   │   ├── services/
│   │   │   ├── api.ts
│   │   │   ├── authService.ts
│   │   │   ├── datasetService.ts
│   │   │   ├── chatService.ts
│   │   │   └── exportService.ts
│   │   ├── types/
│   │   │   ├── user.ts
│   │   │   ├── dataset.ts
│   │   │   └── chat.ts
│   │   └── utils/
│   │       └── formatters.ts
│   ├── Dockerfile
│   ├── package.json
│   ├── tailwind.config.js
│   └── tsconfig.json
├── infrastructure/
│   ├── docker-compose.yml              # Local: redis + backend + celery-worker
│   ├── docker-compose.prod.yml         # Oracle VM production
│   ├── data/
│   │   └── duckdb/                     # Local DuckDB volume (.gitkeep only)
│   └── scripts/
│       ├── deploy_oracle.sh
│       └── healthcheck.sh
├── .github/
│   └── workflows/
│       ├── ci.yml
│       └── deploy.yml                  # Phase 7
├── .gitignore
├── DESIGN.md
├── PROGRESS.md                         # Session log — read before resuming work
├── README.md
└── LICENSE
```

---

## API Catalog

| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | `/api/v1/auth/register` | Create account |
| POST | `/api/v1/auth/login` | Issue access + refresh tokens |
| POST | `/api/v1/auth/refresh` | Rotate access token |
| GET | `/api/v1/users/me` | Current user profile |
| PATCH | `/api/v1/users/me/active-dataset` | Set `last_active_dataset_id` (ownership-checked) |
| POST | `/api/v1/datasets/upload` | Upload CSV → R2 → enqueue job |
| GET | `/api/v1/datasets` | List user's datasets |
| GET | `/api/v1/datasets/{id}` | Dataset detail |
| PATCH | `/api/v1/datasets/{id}` | Rename dataset |
| DELETE | `/api/v1/datasets/{id}` | Delete dataset + DuckDB table + R2 files |
| GET | `/api/v1/datasets/{id}/metadata` | Profiling + cleaning reports + column mapping |
| GET | `/api/v1/jobs/{id}` | Poll job status/progress/error |
| POST | `/api/v1/datasets/{id}/chat` | Natural language query |
| GET | `/api/v1/datasets/{id}/conversations` | Conversation history (paginated) |
| POST | `/api/v1/datasets/{id}/export` | Trigger export → presigned R2 URL |

**Polling strategy** (reduces Upstash command usage): frontend starts at 2s interval, exponential backoff to 30s max. Job status is read from Supabase, not Redis.

---

## Security Architecture

- **JWT Authentication**: OAuth2 password flow; access token (30 min) + refresh token (7 days).
- **Per-User Dataset Isolation**: DuckDB tables named `u_{user_id}_{dataset_id}` (UUIDs with hyphens → underscores). Supabase RLS on all user-owned tables.
- **Read-Only SQL Execution**: DuckDB connections for chat open `analytics.duckdb` in read-only mode. Blocked via SQLGlot: `DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `CREATE`, `COPY`.
- **SQL Validation**: SQLGlot parse → column existence check → `EXPLAIN` cost gate.
- **File Validation**: Extension, size, MIME, encoding, header/row consistency, zip bomb check.
- **Persistent File Storage**: All uploads go to R2 immediately; never held only in memory.

---

## DuckDB Storage Architecture

**Single database file** shared by API and worker:

```
/data/duckdb/analytics.duckdb
```

**Table naming convention** (used everywhere — upload, export, chat, delete):

```
u_{user_id}_{dataset_id}
```

Examples (UUID `a12b-c34d` → `a12b_c34d`):

```
u_7f3e_2a91_b4c8_d5e6_f7a8_9b0c_1d2e_3f4a_a12b_c34d
u_8a1b_9c2d_3e4f_5a6b_7c8d_9e0f_1a2b_3c4d_e5f6_7a8b
```

**Staging tables** (chunked ingest only):

```
u_{user_id}_{dataset_id}_staging
```

**Benefits**: user isolation, no naming collisions, single file to back up.

---

## Data Upload Flow (Async)

1. User uploads CSV (authenticated).
2. API streams file to R2: `uploads/{user_id}/{dataset_id}.csv`.
3. API creates `datasets` + `jobs` records in Supabase (`status = PENDING`).
4. API enqueues Celery task via Redis with `{dataset_id, user_id, r2_key}`.
5. API returns `{job_id, dataset_id}` immediately.
6. Frontend polls `GET /api/v1/jobs/{job_id}` with backoff.
7. Celery worker (same host as API):
   - Downloads file from R2 to temp path.
   - Runs validation (reject → quarantine in R2).
   - Profiles dataset; computes column embeddings via Gemini; stores in `metadata`.
   - Runs cleaning pipeline (steps 1–7).
   - Writes to DuckDB table `u_{user_id}_{dataset_id}`.
   - Updates Supabase metadata + job `COMPLETED` (or `FAILED` + `error_message`).
8. Frontend fetches `GET /api/v1/datasets/{id}/metadata` and enables chat.

---

## Data Export Flow

| Dataset size | Path |
|--------------|------|
| Estimated < 100 MB | Synchronous in API process |
| ≥ 100 MB | Async Celery task |
| > 5 GB | Celery compresses to `.csv.gz` before R2 upload |

Steps:
1. `POST /api/v1/datasets/{id}/export`
2. Ownership check + verify DuckDB table exists.
3. `COPY (SELECT * FROM u_{user_id}_{dataset_id}) TO ...`
4. Upload to R2: `exports/{user_id}/{dataset_id}.csv`
5. Return presigned URL (1 hour TTL).

---

## Validation Layer

- File extension (`.csv` only for MVP)
- File size (configurable, default 5 GB)
- MIME type detection
- Encoding (UTF-8, UTF-16)
- Header presence and consistency
- Row length consistency
- Empty file rejection
- Zip bomb check

Rejected files → `quarantine/{user_id}/{filename}` in R2, lifecycle delete after 7 days.

---

## Cleaning Pipeline

1. **Missing Value Handling** — fill or drop (configurable per column type).
2. **Whitespace Cleanup** — strip, normalise null representations (`""`, `"N/A"`, `"null"` → NULL).
3. **Date Standardisation** — infer and convert to ISO 8601.
4. **Data Type Inference** — cast to int/float/date/boolean/string.
5. **Column Name Normalisation**:
   - Replace non `[a-zA-Z0-9_]` with `_`
   - Strip leading/trailing underscores
   - Truncate to 64 characters
   - Prefix `col_` if empty or digits-only
   - Store `original_name → sanitised_name` in `metadata.column_name_mapping`
6. **Global Duplicate Removal** — `CREATE TABLE ... AS SELECT DISTINCT * FROM staging`
7. **AI Category Standardisation** (Gemini) — only when ALL of:
   - Column is string type
   - Distinct count is between 2 and 500 (skip above 500)
   - Sample max 200 distinct values sent to LLM
   - LLM returns mapping JSON; apply via `CASE` expression

---

## Robust Chunked Processing (> 500 MB in-memory threshold)

For large files:
1. Read CSV in 100,000-row chunks.
2. Apply cleaning steps **1–4** per chunk.
3. Insert into staging table `u_{user_id}_{dataset_id}_staging`.
4. After all chunks loaded, apply step **5** (column normalisation) on staging.
5. Apply step **6** (global deduplication) → final table `u_{user_id}_{dataset_id}`.
6. Apply step **7** (AI standardisation) on final table.
7. Drop staging table.

---

## Intelligent Column Selection (Wide Datasets)

Triggered when dataset has **> 50 columns**.

1. Load precomputed column embeddings from `metadata.column_embeddings` (computed at profiling time).
2. Embed user question via Gemini `gemini-embedding-001`.
3. Cosine similarity → top 20 columns.
4. Pass only those columns (sanitised name + type + sample values) to SQL prompt.

Embeddings are stored per dataset at profiling time to avoid re-embedding columns on every chat message.

```json
// metadata.column_embeddings
{
  "revenue": [0.12, -0.04, ...],
  "customer_id": [0.88, 0.01, ...]
}
```

---

## Advanced SQL Validation & Cost Estimation

1. **Syntactic**: SQLGlot parse; on failure → retry LLM with error (max 2 attempts).
2. **Semantic**: All referenced columns exist in schema.
3. **Cost**: `EXPLAIN` — abort if estimated scan > 10M rows or Cartesian product detected.
4. **Execution**: Read-only DuckDB connection; limit result rows to 10,000.

---

## Metadata Store (Supabase / PostgreSQL)

**Tables:**

| Table | Key Columns |
|-------|-------------|
| `users` | id, email, hashed_password, full_name, created_at, last_active_dataset_id |
| `datasets` | id, user_id, name, file_path, duckdb_table, status, row_count, column_count, created_at |
| `jobs` | id, user_id, dataset_id, status, progress, error_message, created_at, updated_at |
| `metadata` | id, dataset_id, schema, statistics, profiling_report, cleaning_report, column_name_mapping, column_embeddings |
| `conversations` | id, user_id, dataset_id, question, generated_sql, answer, created_at |

**Foreign Keys:**
- `users.last_active_dataset_id` → `datasets(id)` ON DELETE SET NULL
- `datasets.user_id` → `users(id)` ON DELETE CASCADE
- `jobs.user_id` → `users(id)`, `jobs.dataset_id` → `datasets(id)` ON DELETE CASCADE
- `metadata.dataset_id` → `datasets(id)` ON DELETE CASCADE
- `conversations.dataset_id` → `datasets(id)` ON DELETE CASCADE

**Ownership validation** (application layer) — every dataset operation:

```sql
UPDATE users SET last_active_dataset_id = :dataset_id
WHERE id = :user_id AND EXISTS (
  SELECT 1 FROM datasets WHERE id = :dataset_id AND user_id = :user_id
);
```

**Supabase RLS Policies** (enable on all tables except shared config):

```sql
-- datasets
ALTER TABLE datasets ENABLE ROW LEVEL SECURITY;
CREATE POLICY datasets_select ON datasets FOR SELECT USING (user_id = auth.uid());
CREATE POLICY datasets_insert ON datasets FOR INSERT WITH CHECK (user_id = auth.uid());
CREATE POLICY datasets_update ON datasets FOR UPDATE USING (user_id = auth.uid());
CREATE POLICY datasets_delete ON datasets FOR DELETE USING (user_id = auth.uid());

-- jobs, metadata, conversations: same pattern
CREATE POLICY jobs_all ON jobs FOR ALL USING (user_id = auth.uid());

-- users: read/update own row only
CREATE POLICY users_self ON users FOR ALL USING (id = auth.uid());
```

> **Note**: When using SQLAlchemy with service-role key from the backend, RLS is bypassed — application-layer ownership checks remain mandatory. RLS protects direct Supabase client access.

---

## Redis Strategy (Free-Tier Optimisation)

| Concern | Mitigation |
|---------|------------|
| Upstash 10k commands/day | Redis used **only** as Celery broker — not for job status or caching |
| Job polling | Status read from Supabase `jobs` table |
| Celery results | Disable result backend (`task_ignore_result=True`) for fire-and-forget tasks |
| Local dev | Docker Redis service in `docker-compose.yml` |

---

## Observability & Monitoring

- **Logging**: structlog JSON with `request_id` / `job_id` correlation.
- **Metrics**: Prometheus → Grafana Cloud (free tier).
- **Alerts**: Job failure rate, queue depth, Gemini API error rate.

---

## CI/CD Pipeline

1. Lint (Black, Flake8, MyPy)
2. Unit + integration tests (Pytest, 85%+ coverage target)
3. Security scan (Bandit)
4. Docker build
5. Push to GHCR
6. SSH deploy to Oracle VM (`deploy_oracle.sh`)

---

## Testing Strategy

| Type | Scope |
|------|-------|
| Unit | validation, cleaning, sql_validator, embedding similarity |
| Integration | upload flow, chat flow, export flow (test DB + temp DuckDB file) |
| Performance | Locust — 10 concurrent uploads + 50 chat queries |
| Security | JWT expiry, SQL injection attempts, malicious file uploads |

---

## Docker Architecture (Local Dev)

```
docker compose up
├── redis          (broker — local only)
├── backend        (FastAPI on :8000)
└── celery-worker  (shares duckdb volume with backend)
```

Shared volume: `./data/duckdb:/data/duckdb`

Frontend runs separately: `cd frontend && npm run dev` (proxies to `:8000`).

---

## Deployment Strategy

| Stage | Platform | Cost |
|-------|----------|------|
| **Development** | Local Docker Compose + `npm run dev` | $0 |
| **MVP** | Oracle VM (API + worker + DuckDB) + Vercel (frontend) + Supabase + Upstash + R2 | $0 |
| **Production** | Larger VM / ECS + Supabase Pro + Upstash Pro + R2 | ~$50–$200/mo |

---

# Concrete Implementation Plan

Phases are sequential unless marked **(parallel)**. Each task lists files to create/modify and acceptance criteria.

---

## Phase 0 — Foundation (Est. 3–5 days)

**Goal**: Auth works, files upload to R2, Supabase schema exists, app boots.

### 0.1 Project bootstrap
| Task | Files | Done when |
|------|-------|-----------|
| FastAPI app factory + CORS + router mount | `main.py`, `api/v1/__init__.py` | `GET /health` returns 200 |
| Expand settings | `core/config.py`, `.env.example` | All env vars documented |
| Structured logging | `utils/logger.py` | JSON logs with request ID |
| R2 client | `utils/r2_client.py` | Upload/download/delete smoke test passes |

### 0.2 Database
| Task | Files | Done when |
|------|-------|-----------|
| SQLAlchemy engine + session | `core/database.py` | Connects to Supabase |
| Alembic init + initial migration | `migrations/versions/001_initial.py` | `alembic upgrade head` creates all tables |
| Models | `models/*.py` | Match schema in this doc |

### 0.3 Authentication
| Task | Files | Done when |
|------|-------|-----------|
| Password hashing + JWT | `core/security.py` | Unit test: hash/verify round-trip |
| `get_current_user` dependency | `core/dependencies.py` | Invalid token → 401 |
| Auth endpoints | `api/v1/auth.py`, `schemas/user.py` | Register → login → access protected route |
| Refresh token endpoint | `api/v1/auth.py` | Expired access + valid refresh → new access token |

### 0.4 Dataset upload (sync only — no Celery yet)
| Task | Files | Done when |
|------|-------|-----------|
| Upload endpoint | `api/v1/datasets.py`, `schemas/dataset.py` | CSV saved to R2, `datasets` row created |
| List/delete datasets | `api/v1/datasets.py` | User sees only own datasets |

**Phase 0 exit criteria**: `curl` register → login → upload CSV → file appears in R2 → dataset row in Supabase.

---

## Phase 1 — Async Processing (Est. 3–4 days)

**Goal**: Celery processes uploads end-to-end; frontend can poll job status.

### 1.1 Celery setup
| Task | Files | Done when |
|------|-------|-----------|
| Celery app | `tasks/worker.py` | Worker starts, connects to Redis |
| Docker Compose Redis | `infrastructure/docker-compose.yml` | `docker compose up` starts redis + worker |
| Job model + endpoints | `api/v1/jobs.py`, `schemas/job.py` | `GET /jobs/{id}` returns status/progress |

### 1.2 Validation layer
| Task | Files | Done when |
|------|-------|-----------|
| File validation | `services/validation.py`, `tests/unit/test_validation.py` | Rejects bad MIME, encoding, zip bomb, empty file |
| Quarantine flow | `tasks/process_upload.py` | Invalid file moved to R2 `quarantine/` |

### 1.3 Upload pipeline task
| Task | Files | Done when |
|------|-------|-----------|
| Process upload task | `tasks/process_upload.py` | Upload enqueues job; worker validates + updates job status |
| Wire upload endpoint | `api/v1/datasets.py` | Returns `job_id` immediately |

**Phase 1 exit criteria**: Upload CSV → job goes PENDING → PROCESSING → COMPLETED (validation only, no DuckDB yet).

---

## Phase 2 — DuckDB + Chunked Ingest (Est. 4–5 days)

**Goal**: Cleaned data lands in DuckDB; chunked processing works for large files.

### 2.1 Storage layer
| Task | Files | Done when |
|------|-------|-----------|
| DuckDB connection manager | `services/storage.py` | Read-write + read-only connections to shared file |
| Table lifecycle | `services/storage.py` | Create, exists, drop `u_{user_id}_{dataset_id}` |
| Persist `duckdb_table` on dataset row | `models/dataset.py` | Table name stored in Supabase |

### 2.2 Chunked ingest
| Task | Files | Done when |
|------|-------|-----------|
| CSV chunk reader | `services/cleaning.py` | 100k-row chunks without OOM |
| Staging → final flow | `tasks/process_upload.py` | Large file ends in final table |
| Integration test | `tests/integration/test_upload_flow.py` | 1M-row CSV processed correctly |

**Phase 2 exit criteria**: Upload 100k+ row CSV → DuckDB table queryable → row count matches metadata.

---

## Phase 3 — Profiling + Cleaning (Est. 4–5 days)

**Goal**: Full data quality pipeline with reports exposed via API.

### 3.1 Profiling
| Task | Files | Done when |
|------|-------|-----------|
| Profiling service | `services/profiling.py`, `tests/unit/test_profiling.py` | Stats, types, samples, duplicate count |
| Column embeddings at profile time | `services/embedding.py`, `services/openrouter.py` | Embeddings saved to `metadata.column_embeddings` |

### 3.2 Cleaning pipeline
| Task | Files | Done when |
|------|-------|-----------|
| Steps 1–6 | `services/cleaning.py`, `tests/unit/test_cleaning.py` | Nulls, whitespace, dates, types, column names, dedupe |
| Step 7 AI standardisation | `services/cleaning.py` | Only runs for eligible columns; skips > 500 distinct |
| Metadata endpoint | `api/v1/metadata.py`, `schemas/dataset.py` | `GET /datasets/{id}/metadata` returns reports |

### 3.3 Wire into upload task
| Task | Files | Done when |
|------|-------|-----------|
| Full pipeline | `tasks/process_upload.py` | Upload → validate → profile → clean → store → metadata |

**Phase 3 exit criteria**: Upload messy CSV → metadata shows cleaning report + column mapping + correct row counts.

---

## Phase 4 — NL-to-SQL Chat (Est. 5–7 days)

**Goal**: Users ask questions in natural language and get accurate answers.

### 4.1 Gemini client
| Task | Files | Done when |
|------|-------|-----------|
| HTTP client with retries | `services/openrouter.py` | Chat + embedding calls work; timeouts handled |

### 4.2 SQL generation + validation
| Task | Files | Done when |
|------|-------|-----------|
| SQL generator | `services/sql_generator.py` | Question → valid DuckDB SQL |
| SQL validator | `services/sql_validator.py`, `tests/unit/test_sql_validator.py` | Blocks DDL/DML, bad columns, expensive queries |
| Column selection | `services/embedding.py` | Wide dataset uses top-20 columns |

### 4.3 Chat endpoints
| Task | Files | Done when |
|------|-------|-----------|
| Chat endpoint | `api/v1/chat.py`, `schemas/chat.py` | Question → SQL → result → NL answer |
| Conversation history | `api/v1/chat.py` | `GET /datasets/{id}/conversations` paginated |
| Integration test | `tests/integration/test_chat_flow.py` | 5 sample questions return correct aggregates |

**Phase 4 exit criteria**: Ask "What is the average revenue by region?" → correct SQL → readable answer → saved in conversations.

---

## Phase 5 — Frontend (Est. 5–7 days) **(parallel with Phase 4 after Phase 2)**

**Goal**: Full user-facing UI.

| Task | Files | Done when |
|------|-------|-----------|
| Auth pages + token storage | `pages/Login.tsx`, `Register.tsx`, `hooks/useAuth.ts` | Login persists across refresh |
| Upload + job polling | `UploadWidget.tsx`, `useJobPolling.ts` | Progress bar + error display |
| Dashboard + dataset list | `Dashboard.tsx`, `DatasetList.tsx` | List, rename, delete datasets |
| Profiling report view | `ProfilingReport.tsx` | Shows stats + cleaning summary + original column names |
| Chat interface | `ChatInterface.tsx`, `MessageBubble.tsx` | Send question, see answer + SQL |
| Export button | `exportService.ts` | Download cleaned CSV via presigned URL |
| Active dataset selection | `DatasetView.tsx`, `users` API hook | Remembers last viewed dataset |

**Phase 5 exit criteria**: Complete user journey in browser without curl.

---

## Phase 6 — Export + User Management (Est. 2–3 days)

| Task | Files | Done when |
|------|-------|-----------|
| Sync/async export | `api/v1/export.py`, `tasks/export_dataset.py` | < 100 MB sync; large async |
| Gzip for > 5 GB | `tasks/export_dataset.py` | Compressed export downloadable |
| User endpoints | `api/v1/users.py` | Active dataset PATCH with ownership check |
| Dataset rename | `api/v1/datasets.py` | PATCH updates name |

**Phase 6 exit criteria**: Export cleaned dataset; rename works; active dataset persists.

---

## Phase 7 — Observability + CI/CD + Deploy (Est. 3–4 days)

| Task | Files | Done when |
|------|-------|-----------|
| Prometheus metrics | `utils/metrics.py` | `/metrics` endpoint exposes request/job counters |
| Locust script | `tests/performance/locustfile.py` | 10 upload + 50 chat scenario runs |
| CI pipeline | `.github/workflows/ci.yml` | Lint + test on every push |
| Deploy pipeline | `.github/workflows/deploy.yml`, `scripts/deploy_oracle.sh` | Push to main → VM redeploys |
| Health check script | `scripts/healthcheck.sh` | Checks API, Redis, DuckDB file, disk space |

**Phase 7 exit criteria**: GitHub Actions green; MVP live on Oracle VM + Vercel; Grafana dashboard shows metrics.

---

## Implementation Order Summary

```
Phase 0 ──► Phase 1 ──► Phase 2 ──► Phase 3 ──► Phase 4
                                      │              │
                                      └──────► Phase 5 (frontend, start after Phase 2)
Phase 4 ──► Phase 6 ──► Phase 7
```

**Total estimate**: 30–40 days solo developer.

---

## Resume Summary

Built a secure, cost-optimised AI-powered Data Analytics Assistant on free cloud tiers (Oracle VM, Supabase, Upstash, Cloudflare R2, Gemini API). Features include JWT authentication, async Celery processing, PostgreSQL metadata, co-located DuckDB analytics, chunked file handling, global deduplication, Gemini embedding-based column selection, SQLGlot validation, cost-based query execution, Dockerized deployment, and CI/CD with performance testing. Designed with a clear upgrade path to production-grade paid services.