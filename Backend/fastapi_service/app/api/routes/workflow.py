import asyncio
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import APIError, AuthenticatedUser, HttpClient, RequestSettings
from app.core.workflow import Actor
from app.schemas.api import SuccessEnvelope
from app.schemas.workflow import StaffUpdate, Status, Submission, Verification
from app.services.triage import suggest
from app.services.voice_service import VoiceService
from app.services.workflow import Workflow

router = APIRouter(tags=["feedback workflow"])


def roles(*allowed: str):
    async def resolve(user: AuthenticatedUser, client: HttpClient, settings: RequestSettings):
        profile = user.profile
        if profile.id != user.user_id or profile.role not in allowed:
            raise APIError(403, "forbidden", "This account cannot use this operation.")
        actor = Actor(user.user_id, profile.role, profile.store_id)
        try:
            actor.scope()
        except PermissionError:
            raise APIError(403, "store_required", "Ask your manager to assign a store.")
        return Workflow(client, settings, actor)
    return resolve


Portal = Annotated[Workflow, Depends(roles("customer", "user", "staff", "manager"))]
Worker = Annotated[Workflow, Depends(roles("staff", "manager"))]
Manager = Annotated[Workflow, Depends(roles("manager"))]


@router.post("/feedback/submit", status_code=201)
async def submit(body: Submission, request: Request, workflow: Portal) -> SuccessEnvelope[dict]:
    actor = workflow.actor
    if not actor.can_submit(body.store_id) or (
        actor.role in ("customer", "user") and body.channel == "staff_shift_note"
    ):
        raise APIError(403, "forbidden", "Choose an authorized store and channel.")
    stores = await workflow.request("GET", "stores", {
        "store_id": f"eq.{body.store_id}", "select": "store_id", "limit": 1,
    })
    if not stores:
        raise APIError(422, "invalid_store", "Choose a listed store.")
    try:
        prediction, cleaned = await run_in_threadpool(
            request.app.state.ml_service.classify_feedback, body.feedback_text
        )
    except APIError:
        raise
    except Exception:
        raise APIError(503, "ml_unavailable", "Classification failed. Nothing was saved. Check the model runtime.") from None
    feedback_id = "FB-" + uuid4().hex.upper()
    voice = body.input_mode == "voice"
    rpc = "submit_storepulse_voice" if voice else "submit_storepulse_feedback"
    saved = await workflow.request("POST", "rpc/" + rpc, payload={
        "p_submitter": str(actor.id), "p_feedback_id": feedback_id,
        "p_store": body.store_id, "p_channel": body.channel,
        "p_text": body.feedback_text, "p_clean": cleaned, "p_prediction": {**prediction, **body.metadata()} if voice else prediction,
    })
    request.app.state.breakdown_until = 0
    suggestion = await suggest(VoiceService(request.app.state.http_client, request.app.state.settings), {
        **prediction, **body.metadata(), "text": body.feedback_text,
        "feedback_id": feedback_id, "store_id": body.store_id,
    })
    request.app.state.queue_events.notify(body.store_id, actor.id)
    return SuccessEnvelope(data={"feedback_id": feedback_id, "classification": prediction, "triage": suggestion,
                                 "resolution": saved, **body.metadata()}, message="Feedback received.")


@router.get("/resolutions")
async def resolutions(request: Request, workflow: Portal, response: Response, status: Status | None = None,
                      offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=50)) -> SuccessEnvelope[dict]:
    response.headers["Cache-Control"] = "private, no-store"
    version, _ = request.app.state.queue_events.snapshot(workflow.actor)
    page = await workflow.list(status, offset, limit)
    return SuccessEnvelope(data={**page, "version": version}, message="Issue queue.")


@router.get("/resolutions/changes")
async def changes(request: Request, response: Response, workflow: Portal,
                  after: str = Query(pattern="^[a-f0-9]{32}$")) -> SuccessEnvelope[dict]:
    response.headers["Cache-Control"] = "private, no-store"
    version, event = request.app.state.queue_events.snapshot(workflow.actor)
    if after == version:
        try:
            await asyncio.wait_for(event.wait(), timeout=12)
        except asyncio.TimeoutError:
            pass
    # Never send record contents on this channel. A fresh authorized read follows.
    return SuccessEnvelope(data={"refresh": True}, message="Refresh queue.")


@router.patch("/resolutions/{resolution_id}/staff-update")
async def staff_update(request: Request, resolution_id: UUID, body: StaffUpdate, workflow: Worker) -> SuccessEnvelope[dict]:
    saved = await workflow.update(resolution_id, body)
    request.app.state.queue_events.notify(saved["store_id"], saved.get("submitted_by"))
    return SuccessEnvelope(data=saved, message="Progress saved.")


@router.patch("/resolutions/{resolution_id}/manager-verify")
async def verify(request: Request, resolution_id: UUID, body: Verification, workflow: Manager) -> SuccessEnvelope[dict]:
    saved = await workflow.update(resolution_id, body)
    request.app.state.queue_events.notify(saved["store_id"], saved.get("submitted_by"))
    return SuccessEnvelope(data=saved, message="Review saved.")

