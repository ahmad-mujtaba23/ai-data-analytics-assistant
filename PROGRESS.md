# Project Progress Log

> **Read this file first** when resuming work. It records what was decided, what was built, and what to do next.
>
> Architecture details live in [DESIGN.md](./DESIGN.md). This file is the **session history + task tracker**.

---

## File Retention Policy

**Do not delete any file listed in `DESIGN.md`**, even if it is an empty stub for a future phase. Only remove generated junk (`.DS_Store`, `__pycache__`, `.venv/`, local caches). To verify the tree: all 108 paths in `DESIGN.md → File Directory Structure` must exist.

---

## Quick Status (last updated: 2026-07-05)

| Item | Status |
|------|--------|
| **Current phase** | **Phase 3 complete** → start Phase 4 (NL-to-SQL chat) |
| **Supabase API verify** | `python scripts/verify_supabase.py` → API + Postgres OK |
| **Migrations** | `alembic upgrade head` applied (revision 001) |
| **Backend** | Auth, datasets (full pipeline), users, jobs, metadata API |
| **Frontend** | Empty scaffold only (Phase 5) |
| **Celery / async** | Worker + validation + DuckDB ingest — **live-tested via Docker** |
| **Docker stack** | `redis` + `backend` + `celery-worker` all running; compose uses `env_file: ../backend/.env` |
| **DuckDB pipeline** | Full validate → profile → clean → ingest (Phase 3) |
| **Metadata API** | `GET /datasets/{id}/metadata` returns profiling + cleaning reports |
| **NL-to-SQL chat** | Returns 501 (Phase 4) |
| **Export** | Returns 501 (Phase 6) |
| **Tests** | 30 passing (profiling, cleaning, gemini client, embedding, edge cases); E2E passed |

---

## Key Decisions (do not re-litigate)

1. **LLM provider:** Google Gemini API (AI Studio free tier) — no Ollama, OpenRouter, or OpenAI.
   - Chat/SQL: `gemini-2.5-flash`
   - Embeddings: `gemini-embedding-001`
   - Key: [aistudio.google.com/apikey](https://aistudio.google.com/apikey)

2. **Deployment (MVP):** FastAPI + Celery + DuckDB **co-located** on one Oracle Cloud VM.
   - Single DuckDB file: `/data/duckdb/analytics.duckdb`
   - Frontend on Vercel/Netlify
   - Do **not** split API (Render) and worker (Oracle) — they cannot share embedded DuckDB.

3. **DuckDB table naming:** `u_{user_id}_{dataset_id}` (UUID hyphens → underscores).
   - Staging: `u_{user_id}_{dataset_id}_staging`
   - Helper: `backend/app/services/storage.py` → `table_name()`, `staging_table_name()`

4. **Redis usage:** Broker only for Celery. Job status stored in Supabase `jobs` table (not Redis).

5. **Metadata DB:** Supabase PostgreSQL via SQLAlchemy + Alembic (`DATABASE_URL`).

6. **Supabase API keys:** Use `SUPABASE_PUBLISHABLE_KEY` + `SUPABASE_SECRET_KEY` (Python: `supabase-py` in `app/core/supabase_client.py`). `@supabase/server` is Node-only.
7. **Auth:** Custom JWT (FastAPI-owned) — **not** Supabase Auth tokens.
   - `SECRET_KEY` in `.env` signs access + refresh tokens
   - Register/login via `/api/v1/auth/*`; passwords in our `users` table (bcrypt)
   - Supabase keys are for DB/R2 only, not user session JWTs

---

## Session History

### Session 1 — Design analysis
- Analyzed `DESIGN.md`; identified weaknesses (Ollama/OpenRouter conflict, split DuckDB deployment, table naming, missing APIs, etc.).

### Session 2 — Design fixes + implementation plan
- Rewrote `DESIGN.md` with all fixes and a 7-phase concrete plan.
- Switched to OpenRouter-only (later migrated to OpenAI API in Session 11); co-located deployment model.
- Updated `docker-compose.yml`, `config.py`, `.env.example`, `storage.py`.
- Removed `infrastructure/scripts/setup_ollama.sh`.
- Added `infrastructure/scripts/deploy_oracle.sh`.

### Session 3 — Directory alignment + Phase 0
- Aligned file tree with updated `DESIGN.md`.
- **Added files:** `api/v1/users.py`, `api/v1/metadata.py`, `services/openrouter.py`, Alembic migration `001_initial_schema.py`.
- **Implemented Phase 0 backend:**
  - `main.py` — FastAPI app, CORS, request-ID middleware, `/health`
  - `core/` — config, database, security (JWT + refresh), dependencies
  - `models/` — User, Dataset, Job, DatasetMetadata, Conversation
  - `schemas/` — Pydantic request/response models
  - `api/v1/auth.py` — register, login, refresh
  - `api/v1/users.py` — GET `/me`, PATCH `/me/active-dataset`
  - `api/v1/datasets.py` — upload (R2), list, get, rename, delete
  - `api/v1/jobs.py` — GET job by id
  - `api/v1/metadata.py` — GET metadata (404 until Phase 3)
  - `api/v1/chat.py`, `export.py` — 501 stubs for later phases
  - `utils/logger.py`, `utils/r2_client.py`
- **Tests:** `tests/unit/test_security.py`, `tests/unit/test_health.py`, `tests/conftest.py`
- Phase 1–7 service/task files left as one-line stubs.

### Session 4 — Cleanup + progress log
- Removed junk only: `.DS_Store`, `__pycache__`, failed `backend/.venv`, root `venv/`.
- Fixed `.gitignore` (was incorrectly ignoring `DESIGN.md`; now ignores `.venv/`, `.DS_Store`).
- Created `PROGRESS.md` (this file).
- Updated `README.md` to point here.

### Session 13 — GitHub setup
- Initialized git repo on `main` with initial commit (121 files).
- Hardened `.gitignore` — excludes `.env`, `*.duckdb`, venvs, caches.
- Verified `backend/.env` and local DuckDB data are **not** tracked.
- Updated `README.md` with quick-start and GitHub notes.

### Session 12 — OpenAI → Gemini migration
- Switched LLM provider to **Google Gemini API** (AI Studio free tier).
- Updated `config.py` — `GEMINI_API_KEY`, `GEMINI_BASE_URL`, `GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL`.
- Refactored `openrouter.py` → `GeminiClient` with `get_gemini_client()`; backward-compat aliases retained.
- Updated services, tests, `.env.example`, `verify_setup.py`, `scripts/test_gemini_live.py`.
- Updated `DESIGN.md` and `PROGRESS.md`.

### Session 11 — OpenRouter → OpenAI migration
- Switched LLM provider from OpenRouter to **OpenAI API** across docs and code.
- Updated `config.py` — `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL`, `OPENAI_EMBEDDING_MODEL` (legacy `OPENROUTER_*` aliases accepted).
- Refactored `openrouter.py` → `OpenAIClient` with `get_openai_client()`; backward-compat aliases retained.
- Updated `embedding.py`, `cleaning.py`, tests, `.env.example`, `verify_setup.py`.
- Updated `DESIGN.md` and `PROGRESS.md` to reflect OpenAI integration.

### Session 10 — Phase 3 (profiling + cleaning)
- Implemented `profiling.py` — per-column stats, type inference, duplicate detection.
- Extended `cleaning.py` — steps 1–7 (nulls, whitespace, dates, types, rename, dedupe, AI standardise).
- Implemented `openrouter.py` sync client (`embed_texts_sync`, `chat_completion_sync`) with retries (now OpenAI-backed).
- Implemented `embedding.py` — column embeddings at profile time (graceful fallback if OpenAI API fails).
- Refactored `process_upload.py` — validate → profile → clean → metadata upsert.
- Added `MetadataResponse` schema; metadata API returns reports (embeddings excluded).
- Edge-case tests: empty columns, high-cardinality AI skip, OpenAI API failure resilience, 404 metadata.
- Docker E2E: messy CSV → `ready` + metadata reports populated.

### Session 9 — Phase 2 (DuckDB + chunked ingest)
- Expanded `app/services/storage.py` — `table_exists`, `drop_table_if_exists`, `get_table_stats`, `promote_staging_to_final`, `duckdb_connection()` context manager.
- Implemented `app/services/cleaning.py` — `iter_csv_chunks`, `ingest_csv_to_duckdb` (direct for small files, staging for large/100k+).
- Wired DuckDB ingest into `app/tasks/process_upload.py` after validation; persists `duckdb_table`, `row_count`, `column_count`, `status=ready`.
- `DELETE /datasets/{id}` now drops DuckDB table + staging table.
- Tests: `test_storage.py`, `test_cleaning_ingest.py`, extended `test_process_upload.py` + `test_upload_flow.py` (incl. `@pytest.mark.slow` 100k-row test) — 10/10 Phase 2 tests passing.

### Session 8 — Phase 1 Docker E2E verification
- User added `CELERY_BROKER_URL` + `REDIS_URL` to `backend/.env`; started Docker stack.
- **Fixed `infrastructure/docker-compose.yml`:** `${DATABASE_URL}` interpolation was overriding `env_file` with blank strings — Celery fell back to RabbitMQ (`amqp://127.0.0.1:5672`). Now uses `env_file: ../backend/.env` + hardcoded Docker-network overrides only (`REDIS_URL=redis://redis:6379/0`, `CELERY_BROKER_URL`, `DUCKDB_PATH`).
- Rebuilt images (`docker compose up -d --build`); all 3 containers healthy.
- **Live E2E smoke test passed:**
  - Redis `PONG` on `localhost:6379`
  - Celery worker connected to `redis://redis:6379/0`, `process_upload` task registered
  - Valid CSV: job `pending` → `processing` → `completed` (~6s), dataset `uploaded`
  - Invalid CSV: job `failed` with `error_message`, quarantine flow triggered

### Session 7 — Phase 1 (async processing)
- Implemented Celery app in `app/tasks/worker.py` (`task_ignore_result=True`, eager mode for tests).
- Implemented `app/services/validation.py` — extension, empty file, zip/gzip disguise, binary sniff, UTF-8/UTF-16 encoding, header/row consistency.
- Implemented `app/tasks/process_upload.py` — download from R2, validate, quarantine on failure, update job/dataset status in Supabase.
- Extended `app/utils/r2_client.py` with `download_file()` and `move_file()`.
- Wired `POST /datasets/upload` to create `Job`, enqueue Celery task, return `job_id`.
- Added `charset-normalizer` dependency; `CELERY_TASK_ALWAYS_EAGER` config for tests.
- Tests: `test_validation.py`, `test_process_upload.py`, `test_upload_flow.py` — 15/15 passing.

### Session 6 — Phase 0 completed
- User fixed `DATABASE_URL` to Session pooler (`aws-1-ap-northeast-2.pooler.supabase.com`).
- `alembic upgrade head` — all tables created.
- Fixed SQLAlchemy `User`/`Dataset` circular FK relationship.
- Fixed `UploadFile.seek()` bug in dataset upload.
- Smoke test passed: register → login → upload → list.

### Session 5 — Full file tree enforcement
- Expanded `DESIGN.md` with **complete 108-file manifest** (every path explicit).
- Added policy: **never delete** design files, even if empty stubs.
- Verified all 108 files exist (0 missing).
- Created `infrastructure/data/duckdb/.gitkeep` (Docker volume mount).
- Added phase stubs to empty frontend files, `deploy.yml`, `locustfile.py`, `LICENSE`.

---

## File Tree (what exists vs stub)

### Backend — implemented
```
app/main.py
app/core/{config,database,security,dependencies}.py
app/models/{user,dataset,job,metadata,conversation}.py
app/schemas/{user,dataset,job,chat,export}.py
app/api/v1/{__init__,auth,users,datasets,jobs,metadata,chat,export}.py
app/services/storage.py          # DuckDB connection + table lifecycle
app/services/{profiling,cleaning,embedding,openrouter}.py
app/utils/{logger,r2_client,metrics}.py
migrations/{env.py, versions/001_initial_schema.py}
alembic.ini
.env.example
tests/conftest.py
tests/unit/{test_security,test_health}.py
```

### Backend — implemented (Phase 1–3)
```
app/services/{validation,profiling,cleaning,embedding,openrouter}.py
app/tasks/{worker,process_upload}.py
tests/unit/{test_validation,test_profiling,test_cleaning,test_openrouter,test_embedding,test_process_upload,test_storage,test_cleaning_ingest}.py
tests/integration/test_upload_flow.py
```

### Backend — stub (placeholder comment only)
```
app/services/{sql_generator,sql_validator}.py
app/tasks/export_dataset.py
tests/unit/{test_cleaning,test_profiling,test_sql_validator}.py  # pytest.mark.skip
tests/integration/{test_chat_flow,test_export_flow}.py            # pytest.mark.skip
tests/performance/locustfile.py                                   # empty
```

### Frontend — empty scaffold (all files exist, zero implementation)
```
frontend/src/{App,index}.tsx
frontend/src/pages/{Login,Register,Dashboard,DatasetView}.tsx
frontend/src/components/{Upload,Chat,Dashboard,Common}/**
frontend/src/{hooks,services,types,utils}/**
```

### Infrastructure
```
infrastructure/docker-compose.yml       # redis + backend + celery-worker; env_file → ../backend/.env
infrastructure/docker-compose.prod.yml  # Oracle VM prod layout
infrastructure/scripts/{deploy_oracle,healthcheck}.sh
.github/workflows/ci.yml                # lint + test pipeline
.github/workflows/deploy.yml            # empty — fill in Phase 7
```

---

## Phase 0 — Checklist

| Task | Status | Notes |
|------|--------|-------|
| FastAPI boot + `/health` | ✅ | `app/main.py` |
| Config + `.env.example` | ✅ | includes `DATABASE_URL`, Gemini vars |
| Structured logging | ✅ | `utils/logger.py` |
| R2 client | ✅ | `utils/r2_client.py` |
| SQLAlchemy models | ✅ | all 5 tables |
| Alembic migration | ✅ | `001_initial_schema.py` — applied to Supabase |
| JWT auth (register/login/refresh) | ✅ | `api/v1/auth.py` |
| `get_current_user` dependency | ✅ | |
| Dataset upload → R2 | ✅ | sync upload to R2 (Celery added in Phase 1) |
| Dataset list/get/rename/delete | ✅ | |
| Users `/me` + active dataset | ✅ | |
| Phase 0 exit smoke test | ✅ | register → login → upload CSV → list datasets |
| JWT `SECRET_KEY` in `.env` | ✅ | generated |
| Unit tests (security + health) | ✅ | 4/4 passing |
| API server `/health` | ✅ | runs via `uvicorn app.main:app --reload` |
| Docker required for Phase 0 | **No** | Docker needed from Phase 1 (Redis + Celery) |

---

## Phase 1 — Checklist

| Task | Status | Notes |
|------|--------|-------|
| Celery app (`task_ignore_result=True`) | ✅ | `app/tasks/worker.py` |
| Redis broker (Docker) | ✅ | `infrastructure-redis-1` on `:6379` |
| Celery worker connects to Redis | ✅ | `Connected to redis://redis:6379/0` |
| File validation layer | ✅ | `app/services/validation.py` |
| Quarantine flow (invalid files) | ✅ | `move_file` → `quarantine/{user_id}/{filename}` |
| `process_upload` Celery task | ✅ | download → validate → update job/dataset |
| Upload returns `job_id` | ✅ | `POST /datasets/upload` |
| Job polling endpoint | ✅ | `GET /jobs/{id}` — status/progress/error |
| R2 download + move helpers | ✅ | `utils/r2_client.py` |
| Unit tests (validation + task) | ✅ | 10 tests |
| Integration test (upload wiring) | ✅ | `test_upload_flow.py` |
| Docker E2E smoke test | ✅ | valid CSV → completed; invalid → failed |
| Phase 1 exit criteria | ✅ | Upload → job PENDING → PROCESSING → COMPLETED (validation only, no DuckDB) |

---

## Phase 2 — Checklist

| Task | Status | Notes |
|------|--------|-------|
| DuckDB table lifecycle | ✅ | `storage.py` — exists, drop, stats, promote |
| `duckdb_connection()` context manager | ✅ | read-write + read-only |
| CSV chunk reader (100k rows) | ✅ | `cleaning.py` — `iter_csv_chunks` |
| Small file direct ingest | ✅ | pandas → DuckDB final table |
| Large file staging → final | ✅ | chunks → staging → promote → drop staging |
| `process_upload` DuckDB wiring | ✅ | after validation; `status=ready` |
| Persist `duckdb_table`, counts | ✅ | `dataset` row updated in Supabase |
| Delete drops DuckDB table | ✅ | `datasets.py` delete endpoint |
| Unit tests (storage + ingest) | ✅ | 5 tests |
| Integration + 100k slow test | ✅ | `test_upload_flow.py` |
| Phase 2 exit criteria | ✅ | 100k+ rows → DuckDB queryable → counts match |

---

## Phase 3 — Checklist

| Task | Status | Notes |
|------|--------|-------|
| Profiling service | ✅ | `profiling.py` — stats, types, samples, duplicates |
| Cleaning steps 1–6 | ✅ | nulls, whitespace, dates, types, rename, dedupe |
| AI standardisation (step 7) | ✅ | Gemini JSON mapping; skips >500 distinct |
| Column embeddings | ✅ | `embedding.py`; graceful fallback on API failure |
| Gemini sync client | ✅ | `openrouter.py` → Gemini API; retries + timeout |
| Full pipeline in `process_upload` | ✅ | validate → profile → clean → metadata |
| Metadata API | ✅ | `MetadataResponse`; embeddings not exposed |
| Edge-case tests | ✅ | empty cols, AI skip, Gemini fail, 404 metadata |
| Docker E2E | ✅ | messy CSV → metadata reports |
| Phase 3 exit criteria | ✅ | cleaning report + column mapping + correct counts |

---

## What To Do Next

### Phase 4 — NL-to-SQL chat

See [DESIGN.md → Phase 4](./DESIGN.md). Summary:
- Implement `sql_generator.py` + `sql_validator.py`
- Wire `POST /datasets/{id}/chat` using stored column embeddings
- Conversation history persistence

### Run Phase 3 locally (verified)

```bash
cd infrastructure && docker compose up -d --build
# Ensure backend/.env has all secrets; compose loads it via env_file
# Celery/Redis inside Docker use redis://redis:6379/0 (auto-overridden)
# register → login → upload CSV → poll GET /api/v1/jobs/{job_id}
# Expect: job completed; GET /datasets/{id}/metadata returns profiling + cleaning reports
```

---

## Environment Variables Reference

| Variable | Required | Purpose |
|----------|----------|---------|
| `DATABASE_URL` | Yes | Supabase Postgres Session pooler URI (SQLAlchemy) |
| `SUPABASE_URL` | Yes | Supabase project URL |
| `SUPABASE_PUBLISHABLE_KEY` | Yes | Publishable key (`SUPABASE_KEY` alias accepted) |
| `SUPABASE_SECRET_KEY` | Yes | Secret key (`SUPABASE_SERVICE_KEY` alias accepted) |
| `R2_*` | Yes | Cloudflare R2 credentials |
| `REDIS_URL` | Yes (Phase 1+) | `redis://localhost:6379/0` local; `redis://redis:6379/0` in Docker |
| `CELERY_BROKER_URL` | Yes (Phase 1+) | Same as Redis URL; returns 503 on upload if missing |
| `GEMINI_API_KEY` | Yes | All AI calls (`GOOGLE_API_KEY` alias accepted) |
| `GEMINI_MODEL` | No | Default `gemini-2.5-flash` |
| `GEMINI_EMBEDDING_MODEL` | No | Default `gemini-embedding-001` |
| `SECRET_KEY` | Yes | JWT signing |
| `DUCKDB_PATH` | No | Default `/data/duckdb/analytics.duckdb` |

---

## API Endpoints (implemented)

| Method | Path | Phase | Status |
|--------|------|-------|--------|
| GET | `/health` | 0 | ✅ |
| POST | `/api/v1/auth/register` | 0 | ✅ |
| POST | `/api/v1/auth/login` | 0 | ✅ |
| POST | `/api/v1/auth/refresh` | 0 | ✅ |
| GET | `/api/v1/users/me` | 0 | ✅ |
| PATCH | `/api/v1/users/me/active-dataset` | 0 | ✅ |
| POST | `/api/v1/datasets/upload` | 1 | ✅ (async — returns `job_id`) |
| GET | `/api/v1/datasets` | 0 | ✅ |
| GET | `/api/v1/datasets/{id}` | 0 | ✅ |
| PATCH | `/api/v1/datasets/{id}` | 0 | ✅ |
| DELETE | `/api/v1/datasets/{id}` | 0 | ✅ |
| GET | `/api/v1/jobs/{id}` | 1 | ✅ poll job status/progress/error |
| GET | `/api/v1/datasets/{id}/metadata` | 3 | ✅ profiling + cleaning reports |
| POST | `/api/v1/datasets/{id}/chat` | 4 | 501 stub |
| GET | `/api/v1/datasets/{id}/conversations` | 4 | ✅ empty list |
| POST | `/api/v1/datasets/{id}/export` | 6 | 501 stub |

---

## Known Issues / Blockers

1. **Frontend entirely empty** — intentional; Phase 5.
2. **`.github/workflows/deploy.yml` empty** — fill in Phase 7.
3. **`backend/.env` exists locally** — gitignored; never commit. Docker Compose reads it via `env_file`.
4. **Upload requires Redis** — `CELERY_BROKER_URL` must be set; returns 503 if missing.
5. **Docker Compose env pitfall** — do not use `${VAR}` interpolation for secrets in `environment:`; it overrides `env_file` with empty strings. Only hardcode Docker-network overrides (Redis hostname, DuckDB path).

---

## How Agents Should Resume

1. Read this file (`PROGRESS.md`) for status.
2. Read `DESIGN.md` only for architecture/questions not covered here.
3. Check the **What To Do Next** section above.
4. After completing work, **update this file**:
   - Move completed tasks off the checklist.
   - Add a new **Session N** entry under Session History.
   - Update **Quick Status** date and phase.