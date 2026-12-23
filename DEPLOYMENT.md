# Deploy to Vercel
1. Apply migrations first (DATABASE_SETUP.md).
2. Push this folder to a Git repository (or run `npx vercel` inside it). It is a project separate from the frontend.
3. Vercel finds the FastAPI `app` in `app/main.py`; `vercel.json` sets the timeout and excludes tests. Python is pinned by `.python-version`.
4. Project Settings > Environment Variables: everything in `.env.example`. Use the port 6543 database URL, `APP_ENV=production`, `DEBUG=false`, and your real `ALLOWED_ORIGINS`.
5. Deploy, then check `https://<app>.vercel.app/api/v1/health` returns `"database":"up"` and open `/docs`.
6. Smoke test with real Supabase (not covered by the automated tests): register, confirm email, login, upload an image, upload a PDF over 4 MB through `upload-url`, open its signed URL, reset a password.
7. Set `VITE_API_URL` in the frontend project and wire the screens (API_DOCUMENTATION.md).

Notes: request bodies are capped at about 4.5 MB, so larger files must use the signed upload flow. No local disk is used.
