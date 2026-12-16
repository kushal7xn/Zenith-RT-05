from fastapi import APIRouter

from app.schemas.api import SuccessEnvelope

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=SuccessEnvelope[dict[str, str]],
    summary="Check API process health",
)
async def health() -> SuccessEnvelope[dict[str, str]]:
    return SuccessEnvelope(
        data={"status": "ok"},
        message="API process is healthy.",
    )
