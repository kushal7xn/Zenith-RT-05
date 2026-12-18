from uuid import UUID

import httpx

from app.api.dependencies import APIError
from app.core.config import Settings
from app.core.workflow import Actor, transition
from app.schemas.workflow import StaffUpdate, Verification, VOICE_FIELDS
from app.services.image_storage import attach_image_urls
from app.services.postgrest import read_headers
from app.services.triage import triage


class Workflow:
    def __init__(self, client: httpx.AsyncClient, settings: Settings, actor: Actor):
        self.client = client
        self.settings = settings
        self.actor = actor

    async def request(self, method, resource, params=None, payload=None):
        headers = read_headers(self.settings)
        if method == "PATCH":
            headers["Prefer"] = "return=representation"
        try:
            response = await self.client.request(
                method, f"{self.settings.supabase_base_url}/rest/v1/{resource}",
                params=params, headers=headers, json=payload,
            )
            # Allow existing text queues to load before the optional SQL rollout.
            suffix = "," + ",".join(VOICE_FIELDS)
            if (method == "GET" and response.status_code == 400 and params
                    and params.get("select", "").endswith(suffix)
                    and response.json().get("code") == "42703"):
                return await self.request(method, resource, {
                    **params, "select": params["select"].removesuffix(suffix),
                })
            if response.status_code == 409:
                raise APIError(409, "conflict", "The issue changed. Refresh and retry.")
            if not response.is_success:
                raise APIError(503, "workflow_unavailable", "Workflow storage is unavailable. Check the database migration.")
            return response.json()
        except (httpx.RequestError, ValueError) as exc:
            raise APIError(503, "workflow_unavailable", "Could not confirm the result. Refresh the queue before retrying.") from exc

    async def list(self, status, offset, limit):
        customer = self.actor.role in ("customer", "user")
        fields = "id,feedback_id,store_id,status,created_at,updated_at,resolved_at,verified_at"
        if not customer:
            fields += ",assigned_staff_id,staff_note,verified_by_manager_id,manager_note," + ",".join(VOICE_FIELDS)
        params = {**self.actor.scope(), "select": fields, "order": "updated_at.desc,id.asc",
                  "offset": offset, "limit": limit + 1}
        if status:
            params["status"] = f"eq.{status}"
        rows = await self.request("GET", "issue_resolutions", params)
        items = rows[:limit]
        if items:
            ids = ",".join(row["feedback_id"] for row in items)
            records = await self.request("GET", "classified_feedback", {
                "feedback_id": f"in.({ids})",
                "select": "feedback_id,store_id,channel,rating,text,issue_type_id,issue_type,department,severity,confidence,safety_flag,escalate,actionable," + ",".join(VOICE_FIELDS),
            })
            for record in records:
                record["triage"] = triage(record)
            await attach_image_urls(self.client, self.settings, records)
            index = {(r["feedback_id"], r["store_id"]): r for r in records}
            for row in items:
                row["feedback"] = index.get((row["feedback_id"], row["store_id"]))
        return {"items": items, "has_more": len(rows) > limit}

    async def update(self, resolution_id: UUID, update: StaffUpdate | Verification):
        filters = {**self.actor.scope(), "id": f"eq.{resolution_id}"}
        rows = await self.request("GET", "issue_resolutions", filters)
        if not rows:
            raise APIError(404, "not_found", "Issue not found in your store.")
        current = rows[0]
        try:
            changes = transition(self.actor, current, update)
        except PermissionError:
            raise APIError(403, "forbidden", "This role cannot update the issue.")
        except ValueError:
            raise APIError(409, "invalid_transition", "The issue changed. Refresh the queue.")
        # Compare both fields so a stale request cannot overwrite another review.
        filters.update(status=f"eq.{current['status']}", updated_at=f"eq.{current['updated_at']}")
        saved = await self.request("PATCH", "issue_resolutions", filters, changes)
        if not saved:
            raise APIError(409, "conflict", "Another user updated this issue. Refresh the queue.")
        return saved[0]

