import json
import re
import sqlite3
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

USER, TARGET = str(uuid4()), str(uuid4())
STORE = "ST-01XF3"
PENDING = "/api/v1/owner/pending-managers"
ROSTER = "/api/v1/owner/stores-overview"
REVIEW = f"/api/v1/owner/managers/{TARGET}/review"


def test_partial_indexes_from_migration():
    # Exercise the actual index predicates offline, stripping the PostgreSQL schema qualifier.
    path = Path(__file__).resolve().parents[2] / "supabase/migrations/20261218000500_owner_hierarchy.sql"
    db = sqlite3.connect(":memory:")
    db.execute("create table profiles(role text, store_id text, account_status text)")
    for statement in re.findall(r"create unique index [^;]+;", path.read_text(), re.I):
        db.execute(statement.replace("public.profiles", "profiles"))
    db.execute("insert into profiles values ('admin',null,'active')")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("insert into profiles values ('admin',null,'pending')")
    db.execute("insert into profiles values ('manager','A','pending'),('manager','B','active'),('manager','A','active')")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("update profiles set account_status='active' where store_id='A'")
    db.close()


def owner_client(role="admin", status="active", conflict=False):
    pending = dict(id=TARGET, store_id=STORE, account_status="pending")
    active = dict(id=str(uuid4()), store_id="OTHER", account_status="active")

    def handler(req):
        params = req.url.params
        if req.url.path == "/auth/v1/user":
            return httpx.Response(200, json={"id": USER})
        if req.url.path == "/rest/v1/stores":
            return httpx.Response(200, json=[{"store_id": STORE}, {"store_id": "OTHER"}])
        assert req.url.path == "/rest/v1/profiles"
        if params.get("id") == "eq." + USER:
            return httpx.Response(200, json=[dict(
                id=USER, role=role, account_status=status,
                created_at="2026-01-01T00:00:00Z", updated_at="2026-01-01T00:00:00Z",
            )])
        assert params["role"] == "eq.manager"
        if params["select"] == "store_id":
            assert params["account_status"] == "eq.active"
            return httpx.Response(200, json=[{"store_id": "OTHER"}])
        assert role == "admin" and status == "active"
        if req.method == "PATCH":
            assert params["id"] == "eq." + TARGET and params["account_status"] == "eq.pending"
            assert req.headers["prefer"] == "return=representation"
            if pending["account_status"] != "pending":
                return httpx.Response(200, json=[])
            body = json.loads(req.content)
            if conflict and body["account_status"] == "active":
                return httpx.Response(409, json={"code": "23505"})
            pending.update(body)
            return httpx.Response(200, json=[pending])
        if params["account_status"] == "eq.pending":
            assert "store_id" not in params and "id" not in params
            assert params["order"] == "created_at.asc,id.asc"
            assert set(params["select"].split(",")) == {"id","store_id","email","full_name","created_at","account_status"}
            assert req.headers["apikey"] == "test"
            assert req.headers.get("authorization") != "Bearer test-user"
            return httpx.Response(200, json=[pending] if pending["account_status"]=="pending" else [])
        assert params["account_status"] == "in.(active,pending)"
        return httpx.Response(200, json=[pending, active])

    settings = Settings(_env_file=None, supabase_url="https://example.invalid",
                        supabase_anon_key="test", supabase_secret_key="test")
    return TestClient(create_app(settings, httpx.MockTransport(handler)),
                      headers={"Authorization": "Bearer test-user"})


@pytest.mark.parametrize("role,status", [("user","active"), ("customer","active"), ("staff","active"),
                                         ("manager","active"), ("admin","pending"), ("admin","rejected")])
def test_only_active_owner(role, status):
    with owner_client(role, status) as client:
        assert client.get(PENDING).status_code == client.get(ROSTER).status_code == 403
        assert client.patch(REVIEW, json={"account_status": "active"}).status_code == 403


@pytest.mark.parametrize("decision", ["active", "rejected"])
def test_pending_manager_visible_until_review(decision):
    with owner_client() as client:
        response = client.get(PENDING)
        assert response.status_code == 200
        assert "no-store" in response.headers["cache-control"]
        assert response.json()["data"]["items"] == [
            {"id": TARGET, "store_id": STORE, "account_status": "pending"}
        ]
        assert client.patch(REVIEW, json={"account_status": decision}).status_code == 200
        assert client.get(PENDING).json()["data"]["items"] == []


def test_duplicate_assignment_and_rejection():
    with owner_client(conflict=True) as client:
        assert client.patch(REVIEW, json={"account_status": "active"}).status_code == 409
        assert client.patch(REVIEW, json={"account_status": "rejected"}).status_code == 200
        assert client.patch(REVIEW, json={"account_status": "active"}).status_code == 404


def test_roster_and_approval():
    with owner_client() as client:
        assert client.get(PENDING).json()["data"]["items"][0]["id"] == TARGET
        vacant, filled = client.get(ROSTER).json()["data"]["items"]
        assert vacant["pending_count"] == 1 and vacant["manager"] is None
        assert filled["manager"]["store_id"] == "OTHER" and filled["pending_count"] == 0
        assert client.patch(REVIEW, json={"account_status":"active","role":"admin"}).status_code == 422
        assert client.patch(REVIEW, json={"account_status":"active"}).status_code == 200


def test_public_availability_does_not_return_manager_identity():
    with owner_client() as client:
        del client.headers["Authorization"]
        assert client.get(ROSTER).status_code == 401
        assert client.get("/api/v1/stores?manager_availability=true").json()["data"]["items"] == [
            {"store_id": STORE, "manager_assigned": False},
            {"store_id": "OTHER", "manager_assigned": True},
        ]
