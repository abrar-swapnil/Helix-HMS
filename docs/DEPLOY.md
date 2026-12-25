# Deploy Helix HMS: GitHub + Supabase + Render + Vercel

This is the deployment this repository is prepared for:

```
GitHub repo
   ├── Render  (Docker web service, ONE instance)  ──►  Supabase PostgreSQL
   │      └── serves the built React app too  →  https://<service>.onrender.com  (everything works)
   └── Vercel  (optional static frontend)  ──/api rewrite──►  Render backend
```

**Why the backend is not on Vercel:** the API is one long-lived process. Live updates (`/api/events` SSE),
streaming chat (`/api/chat`), in-memory OTP challenges, login lockout/rate limits and the background
janitor all need a persistent process. Vercel Functions do not provide that. Vercel can host the static
React build only, with `/api/*` rewritten to Render. If the Vercel proxy buffers SSE or times out,
simply use the Render URL - it already serves the whole app from one origin.

---

## 1. Supabase (database)

1. Create a project at <https://supabase.com>. Wait until the database is ready.
2. Open **Project Settings → Database → Connection pooling** and copy the **Session pooler** URI
   (port `5432`, host `aws-0-<region>.pooler.supabase.com`).
   The **Transaction pooler** (port `6543`) also works - the app disables prepared statements, which is
   what a transaction pooler requires. Session pooler is the safest default for migrations.
3. URL-encode special characters in the password (`@` → `%40`, `#` → `%23`, `/` → `%2F`).
4. Build the URL with the psycopg driver this app ships with:

   ```
   postgresql+psycopg://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
   ```

   (`postgresql://...` and `postgres://...` are accepted too; the app rewrites them to `postgresql+psycopg://`.)
5. Apply the schema (Alembic creates the 7 tables + indexes; **no data is seeded**):

   ```powershell
   cd backend
   $env:DATABASE_URL = "postgresql+psycopg://...:5432/postgres?sslmode=require"
   .\venv\Scripts\python -m alembic upgrade head
   .\venv\Scripts\python -m alembic current     # must print dae106f92620 (head)
   ```

   No Supabase Auth, Storage or RLS policies are needed: Helix uses its own Argon2/JWT-cookie auth and
   stores uploaded documents in the database. Keep the database password out of git.

## 2. GitHub

```powershell
git status                         # check that backend/.env is NOT listed (.gitignore excludes it)
git add -A
git commit -m "deploy: Postgres/Supabase schema + migrations, runtime migrations in Docker"
git push origin main
```

GitHub Actions (`.github/workflows/ci.yml`) runs the backend tests, the Postgres migration/drift check
and the frontend build on every push.

## 3. Render (backend + frontend, one URL)

1. Render → **New → Blueprint** → pick the repository (`render.yaml` is detected), or
   **New → Web Service** with Runtime **Docker**, root directory = repo root.
2. Environment variables (mark secrets in Render's dashboard, never in the repo):

   | Key | Value |
   |---|---|
   | `APP_ENV` | `production` |
   | `DATABASE_URL` | the Supabase URL from step 1 |
   | `JWT_SECRET` | 64 random characters: `python -c "import secrets; print(secrets.token_hex(32))"` |
   | `STAFF_SIGNUP_CODE` | shared code only staff/judges know (required in production) |
   | `OTP_MODE` | `demo` for a demo (code shown on screen), `twilio` + `TWILIO_*` for real SMS |
   | `HOSPITAL_TIMEZONE` | e.g. `Asia/Dhaka` |

3. Deploy. The container starts with `alembic upgrade head` and then
   `uvicorn ... --workers 1`; if Supabase is unreachable or a migration fails, it exits loudly.
   **Keep exactly one instance and one worker** - SSE, OTP codes and lockouts are in-process.
4. Open `https://<service>.onrender.com/api/health` → `{"status":"ok"}`.
5. The same URL serves the full app. Register the first **admin** using `STAFF_SIGNUP_CODE`
   (the OTP is shown on screen in `demo` mode), then add rooms and doctors.

Render's free tier sleeps after ~15 minutes without traffic (first visit takes up to a minute).
The hosted app cannot reach an Ollama on your PC unless you expose it via tunnel/host and set
`OLLAMA_BASE_URL`; otherwise the chatbot runs in **Basic mode** on live data.

## 4. Vercel (optional static frontend)

1. Vercel → **Add New → Project** → import the same GitHub repo.
2. Settings: **Root Directory** `frontend`, Framework **Vite**, Build Command `npm run build`,
   Output Directory `dist`, Node.js **22** (Vite 8 needs ≥ 20.19 / 22.12).
3. `frontend/vercel.json` rewrites `/api/*` to the Render service
   (`https://helix-hms.onrender.com/api/:path*`). If your Render service has a different name,
   edit that `destination` to `https://<your-service>.onrender.com/api/:path*` and redeploy.
4. Cookies work through the rewrite because the browser only sees the Vercel origin. The CSRF header
   and `credentials: 'same-origin'` in the frontend stay valid. No backend CORS change is needed.
5. Caveats: Render cold starts show up through the rewrite, and Vercel's proxy may buffer or cut
   long-lived SSE/chat streams. If live updates or chat streaming misbehave, use the Render URL directly.

## 5. Post-deploy checklist

- [ ] `GET /api/health` returns `{"status":"ok"}`.
- [ ] Admin sign-up with `STAFF_SIGNUP_CODE` + OTP, then add a room and a doctor.
- [ ] Register receptionist, doctor (same email as the roster entry) and patient; sign in as each role.
- [ ] Reception books an appointment; doctor sees the AI-ordered queue; document upload/download round-trips.
- [ ] Doctor marked unavailable reassigns waiting patients; open dashboards update live.
- [ ] Chat answers (Basic mode is fine) and shows the emergency notice for danger symptoms.
- [ ] Never run `backend/scripts/smoke_postgres.py` or `tests/` against the production database -
      they drop/recreate tables. Use a throwaway test database only.

## Useful checks

```powershell
# offline: show the SQL Alembic would run on Postgres (no DB connection needed)
cd backend
.\venv\Scripts\python -m alembic -x db_url="postgresql+psycopg://u:p@localhost:5432/db" upgrade head --sql

# local test suite (SQLite temp DB) and frontend build/typecheck
.\venv\Scripts\python -m pytest -q
cd ..\frontend; npm run build
```
