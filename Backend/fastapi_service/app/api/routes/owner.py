from collections import Counter
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, Request, Response

from app.api.dependencies import APIError, AuthenticatedUser
from app.api.routes.team import Review
from app.schemas.api import SuccessEnvelope
from app.services.postgrest import _rows, read_headers


def require_owner(user: AuthenticatedUser, response: Response) -> None:
    if user.profile.role != "admin":
        raise APIError(403, "forbidden", "Company Owner access required.")
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/owner", tags=["owner"], dependencies=[Depends(require_owner)])
FIELDS = "id,store_id,email,full_name,created_at,account_status"


async def list_all(request: Request, table: str, fields: str, **filters: str) -> list[dict]:
    rows = []
    while True:
        page, _ = await _rows(request, table, fields, {
            **filters, "offset": str(len(rows)), "limit": "500",
        })
        rows.extend(page)
        if len(page) < 500:
            return rows


@router.get("/pending-managers")
async def pending_managers(request: Request) -> SuccessEnvelope[dict]:
    items = await list_all(request, "profiles", FIELDS, role="eq.manager",
                           account_status="eq.pending", order="created_at.asc,id.asc")
    return SuccessEnvelope(data={"items": items}, message="Pending managers.")


@router.get("/stores-overview")
async def roster(request: Request) -> SuccessEnvelope[dict]:
    stores = await list_all(request, "stores", "store_id,store_name", order="store_name.asc,store_id.asc")
    managers = await list_all(request, "profiles", FIELDS, role="eq.manager",
                              account_status="in.(active,pending)", order="id.asc")
    active = {m["store_id"]: m for m in managers if m["account_status"] == "active"}
    pending = Counter(m["store_id"] for m in managers if m["account_status"] == "pending")
    items = [{**s, "manager": active.get(s["store_id"]), "pending_count": pending[s["store_id"]]}
             for s in stores]
    return SuccessEnvelope(data={"items": items}, message="Store managers.")


@router.patch("/managers/{user_id}/review")
async def review_manager(request: Request, user_id: UUID, review: Review) -> SuccessEnvelope[dict]:
    settings = request.app.state.settings
    headers = read_headers(settings)
    headers["Prefer"] = "return=representation"
    try:
        # The partial unique index arbitrates concurrent approvals in PostgreSQL.
        result = await request.app.state.http_client.patch(
            f"{settings.supabase_base_url}/rest/v1/profiles", headers=headers,
            params={"id": f"eq.{user_id}", "role": "eq.manager", "account_status": "eq.pending",
                    "store_id": "not.is.null", "select": FIELDS},
            json=review.model_dump(),
        )
        if result.status_code == 409 and result.json().get("code") == "23505":
            raise APIError(409, "manager_assigned", "This store already has an active manager.")
        result.raise_for_status()
        rows = result.json()
    except (httpx.HTTPError, ValueError):
        raise APIError(503, "review_unavailable", "Could not verify the decision. Refresh the roster.") from None
    if not rows:
        raise APIError(404, "not_pending", "Manager request no longer pending. Refresh the roster.")
    return SuccessEnvelope(data=rows[0], message="Manager request reviewed.")
