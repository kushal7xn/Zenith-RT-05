import logging

import httpx
from pydantic import ValidationError

from app.api.dependencies import APIError, AuthContext
from app.core.config import Settings
from app.schemas.profiles import Profile

logger = logging.getLogger(__name__)
PROFILE_FIELDS = "id,full_name,email,avatar_url,role,account_status,store_id,created_at,updated_at"


class ProfileService:
    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        self.client = client
        self.settings = settings

    @property
    def endpoint(self) -> str:
        return f"{self.settings.supabase_base_url}/rest/v1/profiles"

    def headers(self, user: AuthContext) -> dict[str, str]:
        return {
            "apikey": self.settings.supabase_user_key.get_secret_value(),
            "Authorization": f"Bearer {user.access_token}",
            "Accept": "application/json",
        }

    async def get_profile(self, user: AuthContext) -> Profile:
        return await self._request(user, "GET")

    async def update_profile(
        self,
        user: AuthContext,
        payload: dict[str, str | None],
    ) -> Profile:
        return await self._request(user, "PATCH", payload)

    async def _request(
        self,
        user: AuthContext,
        method: str,
        payload: dict[str, str | None] | None = None,
    ) -> Profile:
        headers = self.headers(user)
        if method == "PATCH":
            headers["Prefer"] = "return=representation"

        try:
            response = await self.client.request(
                method,
                self.endpoint,
                params={
                    "select": PROFILE_FIELDS,
                    "id": f"eq.{user.user_id}",
                },
                headers=headers,
                json=payload,
            )
        except httpx.RequestError as error:
            logger.warning("Supabase profile request failed (%s).", type(error).__name__)
            raise APIError(
                503,
                "database_unavailable",
                "Profile service is temporarily unavailable.",
            ) from error

        if response.status_code in {401, 403}:
            raise APIError(403, "forbidden", "Profile access was denied.")
        if response.status_code == 429 or response.status_code >= 500:
            logger.warning("Supabase profile service returned HTTP %s.", response.status_code)
            raise APIError(
                503,
                "database_unavailable",
                "Profile service is temporarily unavailable.",
            )
        if not response.is_success:
            logger.warning("Supabase profile service returned HTTP %s.", response.status_code)
            raise APIError(502, "database_error", "Unable to retrieve the profile.")

        try:
            rows = response.json()
            if not isinstance(rows, list) or not rows:
                raise APIError(404, "profile_not_found", "Profile was not found.")
            return Profile.model_validate(rows[0])
        except (ValueError, ValidationError) as error:
            logger.warning("Supabase returned an invalid profile response.")
            raise APIError(502, "database_error", "Unable to retrieve the profile.") from error

