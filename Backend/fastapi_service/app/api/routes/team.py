from typing import Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict

from app.api.dependencies import APIError, AuthenticatedUser, HttpClient, RequestSettings
from app.core.config import Settings
from app.schemas.api import SuccessEnvelope
from app.schemas.profiles import Profile
from app.services.postgrest import read_headers

router = APIRouter(prefix="/team", tags=["team"])


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_status: Literal["active", "rejected"]


def pending_scope(profile: Profile) -> dict[str, str]:
    filters = {"role": "eq.staff", "account_status": "eq.pending"}
    if profile.role != "manager" or not profile.store_id:
        raise APIError(403, "forbidden", "An active manager with a store assignment is required.")
    filters["store_id"] = f"eq.{profile.store_id}"
    return filters


async def pending_rows(
    client: httpx.AsyncClient,
    settings: Settings,
    profile: Profile,
    target: UUID | None = None,
    review: Review | None = None,
) -> list[dict]:
    params = pending_scope(profile)
    params["select"] = "id,full_name,email,store_id,created_at,account_status"
    headers = read_headers(settings)
    body = None
    if review is None:
        params["order"] = "created_at.asc,id.asc"
    else:
        # Apply every scope predicate to the write itself, including pending status.
        params["id"] = f"eq.{target}"
        headers["Prefer"] = "return=representation"
        body = review.model_dump()
    try:
        result = await client.request(
            "PATCH" if review else "GET", f"{settings.supabase_base_url}/rest/v1/profiles",
            headers=headers, params=params, json=body,
        )
        result.raise_for_status()
        return result.json()
    except (httpx.HTTPError, ValueError):
        raise APIError(503, "team_unavailable", "Could not access staff requests. Refresh and retry.") from None


@router.get("/pending-staff")
async def pending_staff(user: AuthenticatedUser, client: HttpClient, settings: RequestSettings,
                        response: Response) -> SuccessEnvelope[dict]:
    response.headers["Cache-Control"] = "private, no-store"
    rows = await pending_rows(client, settings, user.profile)
    return SuccessEnvelope(data={"items": rows, "store_id": user.profile.store_id}, message="Pending staff requests.")


@router.patch("/{user_id}/review")
async def review_staff(user_id: UUID, review: Review, user: AuthenticatedUser,
                       client: HttpClient, settings: RequestSettings) -> SuccessEnvelope[dict]:
    rows = await pending_rows(client, settings, user.profile, user_id, review)
    if not rows:
        raise APIError(404, "not_pending", "No pending staff request in your scope. Refresh the list.")
    return SuccessEnvelope(data=rows[0], message="Staff request reviewed.")
