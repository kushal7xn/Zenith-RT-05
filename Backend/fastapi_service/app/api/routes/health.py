import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError

from app.api.dependencies import APIError, SupabaseAuthUser
from app.services.postgrest import read_headers
from app.schemas.api import SuccessEnvelope

router = APIRouter(tags=["health"])
process_router = APIRouter(tags=["health"])
health_bearer = HTTPBearer(auto_error=False)


async def probe_table(
    client: httpx.AsyncClient,
    settings,
    table: str,
) -> dict[str, object]:
    if settings.supabase_admin_key is None:
        return {"status": "admin_key_missing", "count": None}
    try:
        response = await client.head(
            f"{settings.supabase_base_url}/rest/v1/{table}",
            params={"select": "*"},
            headers=read_headers(settings, count=True),
        )
    except httpx.RequestError:
        return {"status": "error", "count": None}
    if response.status_code in {401, 403}:
        return {
            "status": "permission_denied" if response.status_code == 403 else "unauthorized",
            "count": None,
        }
    if response.status_code == 404:
        return {"status": "missing", "count": None}
    if response.status_code >= 500:
        return {"status": "error", "count": None}
    if not response.is_success:
        return {"status": "error", "count": None}
    content_range = response.headers.get("content-range", "")
    try:
        count = int(content_range.rsplit("/", 1)[1])
    except (IndexError, ValueError):
        return {"status": "error", "count": None}
    return {"status": "empty" if count == 0 else "ok", "count": count}


@process_router.get("/health")
@router.get("/health")
async def live_health(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(health_bearer),
) -> SuccessEnvelope[dict[str, object]]:
    settings = request.app.state.settings
    client = request.app.state.http_client
    if credentials is not None:
        try:
            response = await client.get(
                f"{settings.supabase_base_url}/auth/v1/user",
                headers={
                    "apikey": settings.supabase_user_key.get_secret_value(),
                    "Authorization": f"Bearer {credentials.credentials}",
                },
            )
        except httpx.RequestError as error:
            raise APIError(
                503,
                "auth_unavailable",
                "Authentication service is temporarily unavailable.",
            ) from error
        if response.status_code in {401, 403}:
            raise APIError(401, "unauthorized", "The bearer token is invalid or expired.")
        if not response.is_success:
            raise APIError(503, "auth_unavailable", "Unable to verify the authenticated user.")
        try:
            SupabaseAuthUser.model_validate(response.json())
        except (ValueError, ValidationError) as error:
            raise APIError(401, "unauthorized", "The bearer token is invalid or expired.") from error
    tables = {}
    for table in (
        "feedback",
        "stores",
        "issue_taxonomy",
        "week_calendar",
        "profiles",
        "classified_feedback",
        "emerging_flags",
    ):
        tables[table] = await probe_table(client, settings, table)

    engine_dir = settings.ml_engine_dir
    scripts_present = engine_dir.is_dir()
    data_present = (engine_dir.parent / "data").is_dir()
    model_present = (engine_dir / "models").is_dir()
    output_present = (engine_dir / "output").is_dir()

    return SuccessEnvelope(
        data={
            "status": "ok",
            "database": "connected" if all(
                v["status"] in {"ok", "empty"}
                for v in tables.values()
            ) else "unverified",
            "tables": tables,
            "ai": {
                "scripts_present": scripts_present,
                "artifacts_present": data_present and model_present and output_present,
                "data_present": data_present,
                "models_present": model_present,
                "output_present": output_present,
            },
        },
        message="API process and live Supabase status.",
    )


@process_router.get(
    "/live",
    response_model=SuccessEnvelope[dict[str, str]],
    summary="Check API process health",
)
async def health() -> SuccessEnvelope[dict[str, str]]:
    return SuccessEnvelope(
        data={"status": "ok"},
        message="API process is healthy.",
    )
