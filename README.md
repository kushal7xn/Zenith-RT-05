# StorePulse | Voice of Store Engine · SAFFRON

StorePulse turns multilingual voice and text complaints across retail stores into trackable tickets, using four-tier role-based access to connect customers, staff, managers and the company owner.

**Architecture** — Next.js → FastAPI → Supabase (PostgreSQL/RLS) + Groq Whisper (`whisper-large-v3`) with browser dictation fallback where supported.

## Evaluator Access

Demo credentials for the **Owner (`/owner`)**, **Manager (`/dashboard`)**, and **Staff (`/staff`)** roles are provided in the private hackathon submission portal so evaluators can test the full approval and feedback loop without exposing live credentials in this repository.

Start at [/login](http://localhost:3000/login). Customers submit feedback, staff resolve it, and managers verify or reopen it. The owner approves managers (one active manager per store). Managers approve their own staff.

## Setup

Use Python 3.12, Node.js 22 and a provisioned RT-05 Supabase project. A blank database needs the retail dataset, `profiles.store_id`, expanded profile roles and `issue_resolutions` before the workflow migration. The base profiles migration is `20261215000100_profiles.sql`.

Apply outstanding files once from `Backend/supabase/migrations/` in order.

1. `20261218000100_feedback_workflow.sql`
2. `20261218000200_feedback_profile_read.sql`
3. `20261218000300_team_approvals.sql`
4. `20261218000400_disable_duplicate_profile_trigger.sql`
5. `20261218000500_owner_hierarchy.sql`
6. `20261218000600_voice_feedback.sql`

Then run `NOTIFY pgrst, 'reload schema';` in the SQL Editor. Provision the single owner directly in Supabase.

For classification, place trusted `issue.joblib`, `severity.joblib` and `actionable.joblib` in `ai/ai_engine/models/` and provide `ai/data/issue_taxonomy.csv`.

### Environment

Run from the repository root in PowerShell, then fill in the local files.

```powershell
if (!(Test-Path Backend/fastapi_service/.env)) {
  Copy-Item Backend/fastapi_service/.env.example Backend/fastapi_service/.env
}
if (!(Test-Path storepulse/frontend/.env.local)) {
  Copy-Item storepulse/frontend/.env.example storepulse/frontend/.env.local
}
```

| File | Settings |
| --- | --- |
| `Backend/fastapi_service/.env` | `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` or `SUPABASE_ANON_KEY`, `SUPABASE_SECRET_KEY` or `SUPABASE_SERVICE_ROLE_KEY`, `CORS_ORIGINS` |
| Optional server settings | `GROQ_API_KEY`, `GROQ_TRANSLATION_MODEL`, `OPENAI_API_KEY`, `ML_ENGINE_DIR` |
| `storepulse/frontend/.env.local` | `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `NEXT_PUBLIC_API_URL` |

Use the same Supabase project for both services. Allow the frontend origin on port 3000 in CORS and point the frontend to the API on port 8000.

## Run locally

Open two PowerShell terminals at the repository root.

### Terminal 1 · API

```powershell
Set-Location Backend/fastapi_service
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Terminal 2 · UI

```powershell
Set-Location storepulse/frontend
npm ci
npm run dev
```

Open [portal selection](http://localhost:3000/login) and [API health](http://127.0.0.1:8000/api/v1/health).

## Verified status

- 94 pytest tests passing in the original suite, 105 passing in the latest run including triage and export tests.
- `npx tsc --noEmit` passing.
- 26-route production build passing (`npm run build`).

Keep the nested `storepulse/` frontend checkout and lockfile with the submission. See package notices for licences. This project uses the supplied RT-05 materials and Codex-assisted development.
