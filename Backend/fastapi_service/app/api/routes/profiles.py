from fastapi import APIRouter

from app.api.dependencies import (
    AuthenticatedUser,
    HttpClient,
    RequestSettings,
)
from app.schemas.api import SuccessEnvelope
from app.schemas.profiles import Profile, ProfileUpdate
from app.services.profile_service import ProfileService

router = APIRouter(prefix="/profile", tags=["profiles"])

def get_profile_service(
    client: HttpClient,
    settings: RequestSettings,
) -> ProfileService:
    return ProfileService(client, settings)


@router.get(
    "",
    response_model=SuccessEnvelope[Profile],
    summary="Get the authenticated user's profile",
)
async def get_profile(
    user: AuthenticatedUser,
) -> SuccessEnvelope[Profile]:
    profile = user.profile
    return SuccessEnvelope(data=profile, message="Profile retrieved.")


@router.patch(
    "",
    response_model=SuccessEnvelope[Profile],
    summary="Update permitted fields on the authenticated user's profile",
)
async def update_profile(
    update: ProfileUpdate,
    user: AuthenticatedUser,
    client: HttpClient,
    settings: RequestSettings,
) -> SuccessEnvelope[Profile]:
    payload = update.model_dump(exclude_unset=True)
    profile = await get_profile_service(client, settings).update_profile(user, payload)
    return SuccessEnvelope(data=profile, message="Profile updated.")
