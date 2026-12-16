# Zenith backend

The backend API is the FastAPI service in `fastapi_service/`. It currently
provides health and authenticated profile read/update endpoints using Supabase
Auth, PostgREST, and the existing profile RLS policies.

## Run locally

From `Backend/fastapi_service`:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# Set SUPABASE_URL, SUPABASE_ANON_KEY, and CORS_ORIGINS in .env.
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Swagger: `http://localhost:8000/docs`  
ReDoc: `http://localhost:8000/redoc`

## Test

```powershell
python -m unittest discover -s tests -v
```

For live profile/RLS checks, see the instructions in
[`fastapi_service/README.md`](fastapi_service/README.md). Live checks require a
test Supabase user. Keep `.env` and `.env.test` local; they are ignored by Git.

## Database

The profiles migration is in
[`supabase/migrations/20261215000100_profiles.sql`](supabase/migrations/20261215000100_profiles.sql).
Apply it through the Supabase SQL Editor or Supabase CLI in the intended
project/environment.

## API contract

See [`docs/API_INTEGRATION.md`](docs/API_INTEGRATION.md) for endpoints,
authentication, request/response shapes, and frontend integration requirements.

Do not add dashboard or ML endpoints until their actual data/model contracts are
available. The frontend and ML pipeline are maintained by other team members.
