import json
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

USER, TARGET = str(uuid4()), str(uuid4())
STORE = "ST-01XF3"
PENDING = "/api/v1/team/pending-staff"
REVIEW = f"/api/v1/team/{TARGET}/review"


def portal(role, status="active", store=STORE):
    applicant = dict(id=TARGET, role="staff", store_id=STORE, account_status="pending")

    def handler(req):
        params = req.url.params
        if req.url.path == "/auth/v1/user":
            return httpx.Response(200, json={"id": USER})
        if req.url.path == "/rest/v1/stores":
            assert params["select"] == "store_id,store_name"
            return httpx.Response(200, json=[{"store_id": STORE, "store_name": "Test store"}])
        assert req.url.path == "/rest/v1/profiles"
        if params.get("id") == "eq." + USER:
            return httpx.Response(200, json=[dict(
                id=USER, role=role, store_id=store, account_status=status,
                created_at="2026-01-01T00:00:00Z", updated_at="2026-01-01T00:00:00Z",
            )])
        assert role in ("manager", "admin") and status == "active"
        assert params["role"] == "eq.staff" and params["account_status"] == "eq.pending"
        if role == "manager":
            assert params["store_id"] == "eq." + store
            if store != STORE:
                return httpx.Response(200, json=[])
        else:
            assert "store_id" not in params
        if applicant["account_status"] != "pending":
            return httpx.Response(200, json=[])
        if req.method == "PATCH":
            assert params["id"] == "eq." + TARGET
            assert req.headers["prefer"] == "return=representation"
            payload = json.loads(req.content)
            assert set(payload) == {"account_status"}
            applicant.update(payload)
        return httpx.Response(200, json=[applicant])

    settings = Settings(_env_file=None, supabase_url="https://example.invalid",
                        supabase_anon_key="test", supabase_secret_key="test")
    return TestClient(create_app(settings, httpx.MockTransport(handler)),
                      headers={"Authorization": "Bearer test"})


@pytest.mark.parametrize("role", ["staff", "manager"])
@pytest.mark.parametrize("status,message", [("pending", "Account pending approval"),
                                            ("rejected", "Account rejected")])
def test_inactive_roles(role, status, message):
    with portal(role, status) as c:
        assert c.patch(REVIEW, json={"account_status":"active"}).status_code == 403
        for path in ["/api/v1/resolutions", "/api/v1/overview", "/api/v1/profile",
                     "/api/v1/stores", PENDING]:
            r = c.get(path)
            assert r.status_code == 403 and r.json()["error"]["message"] == message


@pytest.mark.parametrize("decision", ["active", "rejected"])
def test_review(decision):
    body = {"account_status": decision}
    with portal("manager", store="OTHER") as c:
        assert c.get(PENDING).json()["data"]["items"] == []
        assert c.patch(REVIEW, json=body).status_code == 404
    with portal("manager") as c:
        assert c.get(PENDING).json()["data"]["items"][0]["id"] == TARGET
        assert c.patch(REVIEW, json=body).json()["data"]["account_status"] == decision
        assert c.patch(REVIEW, json=body).status_code == 404
        assert not c.get(PENDING).json()["data"]["items"]


@pytest.mark.parametrize("role", ["customer", "user", "staff", "manager", "admin"])
def test_team_denied_without_authority(role):
    with portal(role, store=None) as c:
        assert c.get(PENDING).status_code == 403
        assert c.patch(REVIEW, json={"account_status": "active"}).status_code == 403


def test_public_directory_and_review_validation():
    with portal("manager") as c:
        del c.headers["Authorization"]
        assert c.get("/api/v1/stores").json()["data"]["items"][0]["store_id"] == STORE
        assert c.get(PENDING).status_code == 401
        c.headers["Authorization"] = "Bearer test"
        assert c.patch(REVIEW, json={"account_status": "active", "store_id": "OTHER"}).status_code == 422

