# Integration Status

## Wired now

- Existing `/api/v1/*` FastAPI health, ML status/predict, and profile routes remain intact.
- Added public `GET /health` with exact HEAD/count probes for all seven tables. A verified
  bearer token can be supplied for authenticated-table counts; without it, tables that
  deny the service role's SELECT grant report `permission_denied` rather than a false count.
- Added `POST /api/pipeline/ingest` validation and constant-time `X-Pipeline-Key` protection.
- Added authenticated `/api/v1/feedback`, `/api/v1/feedback/{id}`, `/api/v1/overview`,
  `/api/v1/emerging`, `/api/v1/actions` and `/api/v1/escalations`, `/api/v1/stores`,
  `/api/v1/taxonomy`, `/api/v1/weeks`, and `/api/v1/weekly-report`. Queries use the
  confirmed `classified_feedback`, `emerging_flags`, `stores`, `issue_taxonomy`, and
  `week_calendar` contracts with server-side filtering, count queries, and bounded pages.
- Next.js uses real Supabase PKCE/OAuth callback infrastructure, email/password sign-in,
  session refresh/protection via `proxy.ts`, and bearer-token API calls.

## AI/deferred

- `ai-engineer/` and `ai-engineer/submission/` are untouched.
- The pipeline ingestion upsert is deliberately not marked live until finalized artifacts
  are provided; no AI artifacts are fabricated or changed.
- Emerging incidents are read from `emerging_flags`; evidence IDs are split on semicolons
  and capped to bounded result sizes.
- Health counts require either an authenticated user's JWT (RLS read access) or a
  server key with SELECT grants. The configured secret key currently gets a Postgres
  permission-denied response for these tables, so unauthenticated health cannot report
  counts until grants are checked.

## Environment names only

Backend:

- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- `SUPABASE_PUBLISHABLE_KEY`
- `SUPABASE_SECRET_KEY`
- `SUPABASE_SERVICE_ROLE_KEY`
- `PIPELINE_INGEST_KEY`
- `DATABASE_URL`
- `CORS_ORIGINS`
- `REQUEST_TIMEOUT_SECONDS`
- `RATE_LIMIT_REQUESTS`
- `RATE_LIMIT_WINDOW_SECONDS`

Frontend:

- `NEXT_PUBLIC_SUPABASE_URL`
- `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`
- `NEXT_PUBLIC_SUPABASE_ANON_KEY`
- `NEXT_PUBLIC_API_URL`

## Startup

Backend:

```powershell
cd Backend\fastapi_service
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend:

```powershell
cd storepulse\frontend
npm install
npm run dev
```

## Manual Supabase checks

- Confirm `service_role` SELECT grants if exact counts are required on unauthenticated
  `/health`; authenticated calls can use the enabled RLS policies.
- Configure Supabase Auth redirect URLs for `/auth/callback`.
- No production schema, table, or `profiles` changes were made.
