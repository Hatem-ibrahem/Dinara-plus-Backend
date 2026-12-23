# Dinara+ backend (FastAPI + Supabase)

```
pip install -r requirements-dev.txt
cp .env.example .env          # fill in
alembic upgrade head
uvicorn app.main:app --reload # http://localhost:8000/docs
```
Tests need a local PostgreSQL (they drop and recreate `dinara_test`):
`TEST_ADMIN_URL=postgresql://postgres:PASSWORD@localhost/postgres pytest`

Layout: `app/api/v1/endpoints` (routes and their rules), `app/services` (Supabase, files, matching, orders, serialisers),
`app/models`, `app/schemas`, `app/core` (config, JWT, permissions, errors), `alembic`, `tests`, `frontend_integration`.

Docs: API_DOCUMENTATION.md, DATABASE_SETUP.md, DEPLOYMENT.md, TEST_REPORT.md.
