from dataclasses import dataclass, field
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.schemas.profiles import Profile

bearer_scheme = HTTPBearer(auto_error=False)


class APIError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message


class SupabaseAuthUser(BaseModel):
    id: UUID
    email: str | None = None


@dataclass(frozen=True)
class AuthContext:
    user_id: UUID
    email: str | None
    access_token: str = field(repr=False)


def get_settings_from_request(request: Request) -> Settings:
    return request.app.state.settings


def get_http_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.http_client


async def verify_identity(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> AuthContext:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise APIError(401, "unauthorized", "A valid bearer token is required.")

    settings = get_settings_from_request(request)
    client = get_http_client(request)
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

    if response.status_code in {401, 403} or response.status_code == 400:
        raise APIError(401, "unauthorized", "The bearer token is invalid or expired.")
    if response.status_code == 429 or response.status_code >= 500:
        raise APIError(
            503,
            "auth_unavailable",
            "Authentication service is temporarily unavailable.",
        )
    if not response.is_success:
        raise APIError(502, "auth_error", "Unable to verify the authenticated user.")

    try:
        auth_user = SupabaseAuthUser.model_validate(response.json())
    except (ValueError, ValidationError) as error:
        raise APIError(502, "auth_error", "Unable to verify the authenticated user.") from error

    return AuthContext(
        user_id=auth_user.id,
        email=auth_user.email,
        access_token=credentials.credentials,
    )


@dataclass(frozen=True)
class ActiveUser(AuthContext):
    profile: Profile


async def require_authenticated_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> ActiveUser:
    from app.services.profile_service import ProfileService

    user = await verify_identity(request, credentials)
    profile = await ProfileService(get_http_client(request), get_settings_from_request(request)).get_profile(user)
    if profile.id != user.user_id:
        raise APIError(403, "forbidden", "Profile identity mismatch.")
    if profile.account_status == "pending":
        raise APIError(403, "account_pending", "Account pending approval")
    if profile.account_status != "active":
        raise APIError(403, "account_rejected", "Account rejected")
    if profile.role in ("manager", "staff") and not (profile.store_id or "").strip():
        raise APIError(403, "store_required", "A store assignment is required.")
    return ActiveUser(user.user_id, user.email, user.access_token, profile)


AuthenticatedUser = Annotated[ActiveUser, Depends(require_authenticated_user)]


def require_manager(user: AuthenticatedUser) -> None:
    if user.profile.role != "manager":
        raise APIError(403, "forbidden", "Manager access required.")


def require_dashboard_access(user: AuthenticatedUser) -> None:
    if user.profile.role not in ("manager", "admin"):
        raise APIError(403, "forbidden", "Manager or Owner access required.")


HttpClient = Annotated[httpx.AsyncClient, Depends(get_http_client)]
RequestSettings = Annotated[Settings, Depends(get_settings_from_request)]
