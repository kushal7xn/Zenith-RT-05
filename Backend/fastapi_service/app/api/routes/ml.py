from fastapi import APIRouter, Depends, Request
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import require_dashboard_access
from app.schemas.api import SuccessEnvelope
from app.schemas.ml import MLReadiness, MLPrediction, MLPredictionRequest

router = APIRouter(prefix="/ml", tags=["machine learning"])


@router.get(
    "/status",
    response_model=SuccessEnvelope[MLReadiness],
    summary="Check whether ML model assets are available",
)
async def ml_status(request: Request) -> SuccessEnvelope[MLReadiness]:
    readiness = request.app.state.ml_service.readiness()
    return SuccessEnvelope(
        data=MLReadiness(**readiness),
        message="ML readiness checked.",
    )


@router.post(
    "/predict",
    response_model=SuccessEnvelope[MLPrediction],
    summary="Classify one feedback message",
)
async def predict_feedback(
    payload: MLPredictionRequest,
    request: Request,
    _: None = Depends(require_dashboard_access),
) -> SuccessEnvelope[MLPrediction]:
    prediction = await run_in_threadpool(
        request.app.state.ml_service.predict,
        payload.text,
    )
    return SuccessEnvelope(
        data=MLPrediction(**prediction),
        message="Feedback classified.",
    )