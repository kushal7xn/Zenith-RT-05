# FastAPI service

This directory is the independently runnable backend API. Frontend and ML
integration should call its documented endpoints; no frontend UI or model
implementation is included here.

## Setup

Use Python 3.11 or newer. From this directory:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# Set SUPABASE_URL, SUPABASE_ANON_KEY, and CORS_ORIGINS in .env.
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Set `SUPABASE_URL` to the project root (not `/rest/v1/`) and use an anon or
publishable key. Never configure a service-role key. `CORS_ORIGINS` must contain
explicit origins; wildcard CORS is rejected.

Swagger: `http://localhost:8000/docs`  
ReDoc: `http://localhost:8000/redoc`

## Implemented endpoints

- `GET /api/v1/health` — process liveness.
- `GET /api/v1/profile` — verifies the bearer access token and reads the
  authenticated user's own profile.
- `PATCH /api/v1/profile` — updates only `full_name` and/or `avatar_url`.

Profile calls forward the user's JWT to PostgREST, preserving database RLS.
The user ID comes from the verified Supabase Auth response. Role and user ID
cannot be supplied in profile update requests.

Profile routes have a per-process IP rate limit configured by
`RATE_LIMIT_REQUESTS` and `RATE_LIMIT_WINDOW_SECONDS` (default: 60 per 60
seconds). This limiter is not shared across instances; use platform or shared
rate limiting for multi-instance production.

## Automated tests

```powershell
python -m unittest discover -s tests -v
```

Tests use HTTPX mock transports. They do not prove live database policies.

## Live profile/RLS smoke test

Keep local test-user credentials in the ignored `.env.test` file:

```env
TEST_SUPABASE_EMAIL=test-user@example.com
TEST_SUPABASE_PASSWORD=<test-password>
```

Start the API on port 8000, then run:

```powershell
python scripts/live_profile_smoke.py
```

The script prints status codes only. It tests login, own-profile read/update,
normal-user role escalation rejection, and FastAPI profile operations. A second
test user is needed to test cross-user isolation.
