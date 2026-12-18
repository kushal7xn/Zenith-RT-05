import asyncio
import json
from pathlib import Path

import httpx
from dotenv import dotenv_values


SERVICE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = SERVICE_DIR / ".env.test"


def load_test_config() -> tuple[str, str, str, str | None]:
    base_env = dotenv_values(SERVICE_DIR / ".env")
    test_env = dotenv_values(ENV_FILE) if ENV_FILE.exists() else {}

    supabase_url = (base_env.get("SUPABASE_URL") or "").rstrip("/")
    anon_key = base_env.get("SUPABASE_ANON_KEY") or ""
    email = test_env.get("TEST_SUPABASE_EMAIL") or ""
    password = test_env.get("TEST_SUPABASE_PASSWORD") or ""

    if not supabase_url or not anon_key:
        raise RuntimeError("Set SUPABASE_URL and SUPABASE_ANON_KEY in fastapi_service/.env.")
    if not email or not password:
        raise RuntimeError(
            "Set TEST_SUPABASE_EMAIL and TEST_SUPABASE_PASSWORD in ignored "
            "fastapi_service/.env.test."
        )

    return supabase_url, anon_key, email, password


async def main() -> int:
    supabase_url, anon_key, email, password = load_test_config()

    async with httpx.AsyncClient(timeout=15) as client:
        login_response = await client.post(
            f"{supabase_url}/auth/v1/token",
            params={"grant_type": "password"},
            headers={
                "apikey": anon_key,
                "Content-Type": "application/json",
            },
            json={"email": email, "password": password},
        )

        if login_response.status_code != 200:
            try:
                code = login_response.json().get("code", "login_failed")
            except json.JSONDecodeError:
                code = "login_failed"
            print(f"Supabase test login failed: HTTP {login_response.status_code} {code}")
            return 1

        access_token = login_response.json()["access_token"]
        if not access_token:
            print("Supabase test login returned no access token.")
            return 1
        user_id = login_response.json().get("user", {}).get("id")
        if not user_id:
            print("Supabase test login returned no verified user id.")
            return 1

        direct_profile = await client.get(
            f"{supabase_url}/rest/v1/profiles",
            params={
                "select": "id,full_name,email,avatar_url,role,created_at,updated_at",
                "id": f"eq.{user_id}",
            },
            headers={
                "apikey": anon_key,
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/json",
            },
        )
        print(f"Direct Supabase profile RLS read: HTTP {direct_profile.status_code}")

        update_response = await client.patch(
            f"{supabase_url}/rest/v1/profiles",
            params={
                "select": "id,full_name,email,avatar_url,role,created_at,updated_at",
                "id": f"eq.{user_id}",
            },
            headers={
                "apikey": anon_key,
                "Authorization": f"Bearer {access_token}",
                "Prefer": "return=representation",
                "Content-Type": "application/json",
            },
            json={"full_name": "Zenith Live Test"},
        )
        print(f"Direct Supabase profile RLS update: HTTP {update_response.status_code}")

        role_attempt = await client.patch(
            f"{supabase_url}/rest/v1/profiles",
            params={"select": "id,role", "id": f"eq.{user_id}"},
            headers={
                "apikey": anon_key,
                "Authorization": f"Bearer {access_token}",
                "Prefer": "return=representation",
                "Content-Type": "application/json",
            },
            json={"role": "admin"},
        )
        print(f"Normal-user role escalation attempt: HTTP {role_attempt.status_code}")

        fastapi_profile = await client.get(
            "http://127.0.0.1:8000/api/v1/profile",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        print(f"FastAPI profile read: HTTP {fastapi_profile.status_code}")

        fastapi_update = await client.patch(
            "http://127.0.0.1:8000/api/v1/profile",
            headers={"Authorization": f"Bearer {access_token}"},
            json={"full_name": "Zenith Live Test"},
        )
        print(f"FastAPI profile update: HTTP {fastapi_update.status_code}")

        fastapi_role_attempt = await client.patch(
            "http://127.0.0.1:8000/api/v1/profile",
            headers={"Authorization": f"Bearer {access_token}"},
            json={"role": "admin"},
        )
        print(
            "FastAPI role escalation attempt: "
            f"HTTP {fastapi_role_attempt.status_code}"
        )

        checks_passed = (
            direct_profile.status_code == 200
            and update_response.status_code == 200
            and role_attempt.status_code >= 400
            and fastapi_profile.status_code == 200
            and fastapi_update.status_code == 200
            and fastapi_role_attempt.status_code == 422
        )
        return 0 if checks_passed else 1


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except RuntimeError as error:
        print(str(error))
        raise SystemExit(2)
