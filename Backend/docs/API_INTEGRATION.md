# API integration guide

## FastAPI base URL

Development API origin: `http://localhost:8000`. Configure the frontend with
`NEXT_PUBLIC_API_BASE_URL=http://localhost:8000`; production must use its
deployed HTTPS API origin. The FastAPI CORS allow-list is configured with
`CORS_ORIGINS` in `Backend/fastapi_service/.env`.

Swagger: `GET /docs`  
ReDoc: `GET /redoc`  
OpenAPI schema: `GET /openapi.json`

## Response shape

Successful requests:

```json
{
  "success": true,
  "data": {},
  "message": "Operation completed successfully"
}
```

Errors:

```json
{
  "success": false,
  "error": {
    "code": "unauthorized",
    "message": "A valid bearer token is required."
  }
}
```

## FastAPI endpoints

| Feature | Endpoint | Method | Authentication | Request | Response | Errors | Frontend component |
|---|---|---|---|---|---|---|---|
| API process liveness | `/api/v1/health` | GET | Public | None | `data: { "status": "ok" }` | None expected | Operational health check only; not a product feature and does not check database health. |
| ML readiness | `/api/v1/ml/status` | GET | Public | None | `data` contains `ready` and safe asset labels in `missing_assets`. | None expected | Integration console readiness indicator. |
| Classify feedback | `/api/v1/ml/predict` | POST | Supabase access token as `Authorization: Bearer <token>` | `{"text":"Freezer is not cooling."}` | `data` contains issue type, department, severity, actionability, confidence, and escalation flags. | 401 `unauthorized`; 422 `validation_error`; 502 `ml_output_invalid`; 503 `ml_unavailable` | Authenticated ML feedback form. |
| Read current user's profile | `/api/v1/profile` | GET | Supabase access token as `Authorization: Bearer <token>` | No body | `data` contains the caller's profile: `id`, `full_name`, `email`, `avatar_url`, `role`, `created_at`, `updated_at`. | 401 `unauthorized`; 403 `forbidden`; 404 `profile_not_found`; 502 `auth_error`/`database_error`; 503 `auth_unavailable`/`database_unavailable` | Frontend profile view. |
| Update current user's profile | `/api/v1/profile` | PATCH | Supabase access token as `Authorization: Bearer <token>` | JSON object with one or both fields: `full_name` (string up to 120 chars or null), `avatar_url` (HTTPS URL up to 2048 chars or null). Extra fields, including `id`, `email`, and `role`, are rejected. | `data` contains the updated profile. | 401 `unauthorized`; 403 `forbidden`; 404 `profile_not_found`; 422 `validation_error`; 502 `database_error`; 503 `database_unavailable` | Frontend profile-edit form. |

### Request example

```ts
const session = (await supabase.auth.getSession()).data.session;
if (!session) throw new Error("Please sign in.");

const response = await fetch(
  `${process.env.NEXT_PUBLIC_API_BASE_URL}/api/v1/profile`,
  {
    method: "PATCH",
    headers: {
      Authorization: `Bearer ${session.access_token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ full_name: "Store Operator" }),
  },
);

const result = await response.json();
if (!response.ok) {
  throw new Error(result.error?.message ?? "Profile update failed.");
}
```

Do not store the access token in localStorage. The example obtains it from the
existing Supabase session and sends it only in the HTTPS Authorization header.
FastAPI verifies it by calling Supabase Auth's `/auth/v1/user`; profile queries
forward that same user token to PostgREST so the existing RLS rules apply.

## Configuration and running

FastAPI reads `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `CORS_ORIGINS`, and
`REQUEST_TIMEOUT_SECONDS` from `Backend/fastapi_service/.env`. Use the root
Supabase project URL, not a `/rest/v1/` URL. The anon/publishable key is not a
service-role key. Keep secrets out of source control.

The ML service expects the three `.joblib` models and `data/issue_taxonomy.csv`
from the AI project. The default local location is the sibling
`ai-engineer/Zenith-RT-05-ai-engineer`; set `ML_ENGINE_DIR` when deploying with
a different layout. `/api/v1/ml/status` reports missing assets without
revealing local paths.

From `Backend/fastapi_service`:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
python -m unittest discover -s tests -v
```

The UI, bearer-token client, dashboard/data endpoints, and AI/ML services are
owned by other team members and are not part of this backend branch. Add further
endpoints only from confirmed frontend requirements and actual data/model
contracts.
