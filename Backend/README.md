# StorePulse backend

FastAPI validates Supabase sessions and active profiles, scopes workflow requests, serves analytics and manages staff and manager approvals. PostgreSQL handles transactional ticket creation. Local scikit-learn models classify feedback. Groq provides optional Whisper transcription, translation and suggested actions.

Follow the [root setup guide](../README.md) for the RT-05 schema prerequisites, ordered migrations, model artifacts and environment settings. From `Backend/fastapi_service/` on Windows run the following after configuration.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Check `/api/v1/health` and `/api/v1/ml/status`. The authenticated `/api/v1/resolutions` queue includes feedback triage. `GET /api/v1/executive-summary` returns aggregate JSON for the manager's assigned store or all stores for the owner. The owner may optionally filter by `store_id`. Both features use the existing schema.
