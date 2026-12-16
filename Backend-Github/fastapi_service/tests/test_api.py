import json
import unittest
from uuid import UUID

import httpx

from app.core.config import Settings
from app.main import create_app

USER_ID = "2b8a7539-6a78-4d58-ae1d-32d39be1c328"
ACCESS_TOKEN = "test-user-access-token"
PROFILE = {
    "id": USER_ID,
    "full_name": "Store Operator",
    "email": "operator@example.com",
    "avatar_url": None,
    "role": "user",
    "created_at": "2026-01-01T00:00:00Z",
    "updated_at": "2026-01-01T00:00:00Z",
}


class FastAPITests(unittest.IsolatedAsyncioTestCase):
    def reject_profile_query_handler(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/auth/v1/user":
            return httpx.Response(200, json={"id": USER_ID})
        self.fail("Invalid profile request must not reach the profiles table.")

    async def request_app(
        self,
        handler,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        json_body: dict[str, object] | None = None,
    ) -> httpx.Response:
        settings = Settings(
            supabase_url="https://project.supabase.co",
            supabase_anon_key="test-anon-key",
        )
        app = create_app(settings=settings, transport=httpx.MockTransport(handler))
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                return await client.request(
                    method,
                    path,
                    headers=headers,
                    json=json_body,
                )

    async def test_health_is_public_and_uses_response_contract(self) -> None:
        response = await self.request_app(
            lambda _: self.fail("Health check must not call Supabase."),
            "GET",
            "/api/v1/health",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "success": True,
                "data": {"status": "ok"},
                "message": "API process is healthy.",
            },
        )

    async def test_profile_requires_bearer_token(self) -> None:
        response = await self.request_app(
            lambda _: self.fail("Missing token must not call Supabase."),
            "GET",
            "/api/v1/profile",
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "unauthorized")

    async def test_profile_rate_limit_returns_429(self) -> None:
        settings = Settings(
            supabase_url="https://project.supabase.co",
            supabase_anon_key="test-anon-key",
            rate_limit_requests=1,
            rate_limit_window_seconds=60,
        )
        app = create_app(
            settings=settings,
            transport=httpx.MockTransport(
                lambda _: httpx.Response(401, json={"message": "invalid token"})
            ),
        )
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                first = await client.get(
                    "/api/v1/profile",
                    headers={"Authorization": "Bearer expired-token"},
                )
                second = await client.get(
                    "/api/v1/profile",
                    headers={"Authorization": "Bearer expired-token"},
                )

        self.assertEqual(first.status_code, 401)
        self.assertEqual(second.status_code, 429)
        self.assertEqual(second.json()["error"]["code"], "rate_limit_exceeded")
        self.assertIn("Retry-After", second.headers)

    async def test_profile_uses_verified_identity_and_forwards_user_jwt(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/auth/v1/user":
                self.assertEqual(request.headers["authorization"], f"Bearer {ACCESS_TOKEN}")
                return httpx.Response(
                    200,
                    json={"id": USER_ID, "email": "operator@example.com"},
                )

            self.assertEqual(request.url.path, "/rest/v1/profiles")
            self.assertEqual(
                request.url.params["id"],
                f"eq.{UUID(USER_ID)}",
            )
            self.assertEqual(request.headers["authorization"], f"Bearer {ACCESS_TOKEN}")
            self.assertEqual(request.headers["apikey"], "test-anon-key")
            return httpx.Response(200, json=[PROFILE])

        response = await self.request_app(
            handler,
            "GET",
            "/api/v1/profile",
            headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["id"], USER_ID)
        self.assertNotIn(ACCESS_TOKEN, response.text)

    async def test_profile_patch_forwards_only_allowed_fields(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/auth/v1/user":
                return httpx.Response(200, json={"id": USER_ID})
            self.assertEqual(request.method, "PATCH")
            self.assertEqual(
                json.loads(request.content),
                {"full_name": "New Name"},
            )
            self.assertEqual(request.headers["prefer"], "return=representation")
            return httpx.Response(200, json=[{**PROFILE, "full_name": "New Name"}])

        response = await self.request_app(
            handler,
            "PATCH",
            "/api/v1/profile",
            headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
            json_body={"full_name": " New Name "},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["full_name"], "New Name")

    async def test_profile_patch_rejects_role_or_user_id(self) -> None:
        response = await self.request_app(
            self.reject_profile_query_handler,
            "PATCH",
            "/api/v1/profile",
            headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
            json_body={"role": "admin", "id": USER_ID},
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["code"], "validation_error")

    async def test_invalid_supabase_token_is_401(self) -> None:
        response = await self.request_app(
            lambda _: httpx.Response(401, json={"message": "invalid token"}),
            "GET",
            "/api/v1/profile",
            headers={"Authorization": "Bearer expired-token"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("invalid token", response.text)

    async def test_profile_update_rejects_non_https_avatar(self) -> None:
        response = await self.request_app(
            self.reject_profile_query_handler,
            "PATCH",
            "/api/v1/profile",
            headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
            json_body={"avatar_url": "http://example.com/avatar.png"},
        )
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
