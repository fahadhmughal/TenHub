# TenHub Backend

FastAPI backend for TenHub multi-tenant SaaS, deployed on Vercel Python runtime with Supabase Postgres (pooler URL).

## Requirements

- Python 3.11+
- Vercel CLI
- Supabase project
- Stripe account (for billing routes)

## Environment

Create `backend/.env`:

```env
DATABASE_URL=postgresql+asyncpg://postgres:[PASSWORD]@aws-0-[REGION].pooler.supabase.com:6543/postgres?pgbouncer=true
SECRET_KEY=replace-with-random-64-char-secret
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7
STRIPE_SECRET_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...
CORS_ORIGINS=["http://localhost:3000","https://your-frontend.vercel.app"]
ENVIRONMENT=development
```

## Install

```bash
pip install -r requirements.txt
```

## Run Locally

```bash
uvicorn app.main:app --reload --port 8000
```

Base API path: `/api/v1`

## Deploy (Vercel)

From `backend/`:

```bash
vercel --prod
```

Vercel uses:
- entrypoint: `api/index.py`
- config: `vercel.json`

## Notes

- Uses custom JWT auth (no Supabase Auth SDK).
- Uses `NullPool` for serverless compatibility.
- Uses tenant-aware SQL context with `SET LOCAL app.current_tenant`.
