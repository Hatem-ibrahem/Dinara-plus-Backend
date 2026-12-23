# Database setup (Supabase)

1. Create a Supabase project (or use yours). Back it up if it already holds data.
2. Local setup: `python -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt && cp .env.example .env`, then fill `.env`.
3. For migrations use the **Session pooler** URL (port 5432): `DATABASE_URL=postgresql://... alembic upgrade head`
   - Empty project: `0001` creates your schema, `0002` adds fixes.
   - You already ran your SQL file: `0001` detects `public.profiles` and skips; only `0002` applies.
4. Runtime (`.env` / Vercel) uses the **Transaction pooler** URL (port 6543).
5. Auth > URL Configuration: add your frontend URL to the redirect list. Choose whether email confirmation is required.
6. Register your account through the API, then `python -m scripts.make_admin you@example.com`.

## What `0002` changes (please read)
Security holes in the original SQL, reachable by anyone holding the public anon key:
- signup metadata `role: "admin"` created an admin;
- a user could set their own `profiles.role` to `admin`;
- a member could set their organisation's `is_verified` / `is_featured`;
- any member could manage membership; NDA RFQs were readable by everyone.

If your project has been public, check: `select id, email from profiles where role = 'admin';` and
`select id, name_ar from organizations where is_verified or is_featured;`

Additions: organisation columns (`sector_id, working_hours_ar, cover_asset_id, activities, response_time_hours`),
`oem_requests.additional_notes_ar`, tables `thread_reads, support_requests, api_rate_limits`, two code sequences,
RLS on `alembic_version`, and 8 reference sectors. No existing column or table is renamed or removed.

The API connects as the database owner, so it bypasses RLS; authorisation is enforced in the API. RLS protects direct Supabase access.
Remaining: the original policy still lets anyone read every `organizations` column (including registry numbers) directly through Supabase.
