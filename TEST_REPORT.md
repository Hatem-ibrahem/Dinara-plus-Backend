# Test report
Environment: Python 3.12, PostgreSQL 16 (local) with stand-ins for Supabase's `auth` and `storage` schemas.

## Result: 23 tests run, 23 passed, 0 failed
Also run in a fresh virtualenv from `requirements-dev.txt`. One third-party deprecation warning (Starlette TestClient).

| File | Covers |
|---|---|
| test_01_auth | startup, health, CORS, register/login/profile, password flows, validation, mass assignment, bad JWTs, suspended, admin-only |
| test_02_catalog | organisations, machines, directory, listings, search, tiers, media, file validation and access, capacity, bookings, waste orders |
| test_03_trade | RFQ, NDA, quotes, accept/reject, orders, dashboard, negotiation and purchase order, OEM matching |
| test_04_admin_system | verification, admin, report, notifications, rate limit, model/column match, RLS escalation, Supabase HTTP client, all routes exercised |

"All routes exercised" means every one of the 102 operations was called at least once, not that every branch is covered.

Other checks: compile, pyflakes (clean), migrations on an empty DB and on a DB that already had the base schema (and re-run), live uvicorn health/listings/docs.

## Fixed during testing and review
1. App failed to import (unannotated Pydantic class attribute).
2. A revised quote left old terms in its negotiation, so a purchase order could use them (reproduced by a failing test, then fixed).
3. A negotiation linked to a rejected quote could still issue a purchase order.
4. Security holes in the base SQL (see DATABASE_SETUP.md).

## NOT verified
- A real Supabase project: Auth, Storage, emails, pooler, JWKS signing keys. Auth and Storage were faked in tests; the HTTP client was only checked against a mock.
- Vercel: not deployed and `vercel build` not run.
- `0001` is a compacted transcription of your SQL file, not the file itself.
- The frontend is not connected. No load or concurrency tests. No virus scanning of uploads.
