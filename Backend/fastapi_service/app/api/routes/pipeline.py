import secrets

from fastapi import APIRouter, Header, Request

from app.api.dependencies import APIError
from app.schemas.api import SuccessEnvelope
from app.schemas.pipeline import PipelineIngestPayload

router = APIRouter(tags=["pipeline"])


@router.post("/pipeline/ingest")
async def ingest_pipeline(
    payload: PipelineIngestPayload,
    request: Request,
    x_pipeline_key: str | None = Header(default=None, alias="X-Pipeline-Key"),
) -> SuccessEnvelope[dict[str, int]]:
    settings = request.app.state.settings
    configured = settings.pipeline_ingest_key
    if configured is None or not configured.get_secret_value():
        raise APIError(503, "pipeline_ingest_disabled", "Pipeline ingestion is not configured.")
    if x_pipeline_key is None or not secrets.compare_digest(
        x_pipeline_key,
        configured.get_secret_value(),
    ):
        raise APIError(401, "unauthorized", "A valid X-Pipeline-Key is required.")

    # The live public.feedback contract is confirmed by schema.sql.
    # This hook is ready for Member 3 to provide the finalized batch artifact.
    return SuccessEnvelope(
        data={"accepted": len(payload.records), "inserted": 0, "updated": 0, "skipped": 0, "failed": 0},
        message="Ingestion payload is valid; live database upsert requires the finalized pipeline key/client.",
    )
