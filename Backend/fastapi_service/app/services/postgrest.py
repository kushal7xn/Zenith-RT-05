import httpx
from fastapi import Request

from app.api.dependencies import APIError
from app.core.config import Settings


def read_headers(settings: Settings, *, count: bool = False) -> dict[str, str]:
    admin = settings.supabase_admin_key
    if not admin:
        raise APIError(503, "admin_key_missing", "Server database access is not configured.")
    key = admin.get_secret_value()
    headers = {"apikey": key, "Accept": "application/json"}
    # Only legacy service-role JWTs belong in the bearer header.
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {key}"
    if count:
        headers["Prefer"] = "count=exact"
    return headers


async def _rows(
    request: Request,
    table: str,
    fields: str,
    params: dict[str, str],
) -> tuple[list[dict[str, object]], str]:
    settings = request.app.state.settings
    try:
        response = await request.app.state.http_client.get(
            f"{settings.supabase_base_url}/rest/v1/{table}",
            params={"select": fields, **params},
            headers=read_headers(settings),
        )
    except httpx.RequestError:
        raise APIError(502, "database_unavailable", "Dashboard query failed (database_unavailable).")
    voice = ",input_mode,source_language,original_transcript,translated_text"
    if response.status_code == 400 and fields.endswith(voice) and "42703" in response.text:
        return await _rows(request, table, fields.removesuffix(voice), params)
    if response.status_code in {401, 403}:
        raise APIError(502, "rls_restricted", "Dashboard query failed (rls_restricted).")
    if response.status_code == 404:
        raise APIError(502, "table_missing", "Dashboard query failed (table_missing).")
    if response.status_code >= 500:
        raise APIError(502, "database_unavailable", "Dashboard query failed (database_unavailable).")
    if not response.is_success:
        raise APIError(502, "database_error", "Dashboard query failed (database_error).")
    try:
        body = response.json()
    except ValueError:
        raise APIError(502, "database_error", "Dashboard query failed (database_error).")
    if not isinstance(body, list):
        raise APIError(502, "database_error", "Unexpected dashboard response.")
    return body, "ok"


async def _count(
    request: Request,
    table: str,
    params: dict[str, str],
) -> tuple[int | None, str]:
    settings = request.app.state.settings
    try:
        response = await request.app.state.http_client.head(
            f"{settings.supabase_base_url}/rest/v1/{table}",
            params={"select": "*", **params},
            headers=read_headers(settings, count=True),
        )
    except httpx.RequestError:
        raise APIError(502, "database_unavailable", "Dashboard query failed (database_unavailable).")
    if response.status_code in {401, 403}:
        raise APIError(502, "rls_restricted", "Dashboard query failed (rls_restricted).")
    if response.status_code == 404:
        raise APIError(502, "table_missing", "Dashboard query failed (table_missing).")
    if response.status_code >= 500:
        raise APIError(502, "database_unavailable", "Dashboard query failed (database_unavailable).")
    if not response.is_success:
        raise APIError(502, "database_error", "Dashboard query failed (database_error).")
    try:
        return int(response.headers.get("content-range", "").rsplit("/", 1)[1]), "ok"
    except (IndexError, ValueError):
        raise APIError(502, "database_error", "Dashboard query failed (database_error).")


