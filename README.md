# AI Data Analytics Assistant

AI-powered platform for CSV upload, data cleaning, profiling, and natural-language SQL analytics.

**Start here after any break in work:** [PROGRESS.md](./PROGRESS.md) — session log, what's done, what's next.

**Full architecture & implementation plan:** [DESIGN.md](./DESIGN.md)

## Quick start

```bash
# Backend
cd backend
cp .env.example .env   # fill in Supabase, R2, Redis, Gemini API key
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload

# Docker (Redis + Celery worker)
cd infrastructure && docker compose up -d --build
```

## GitHub

This repo tracks implementation progress in `PROGRESS.md`. Never commit `backend/.env` — secrets stay local (see `.gitignore`).