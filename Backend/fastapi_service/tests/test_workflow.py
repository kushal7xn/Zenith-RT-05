import json
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

USER = str(uuid4())
TICKET = str(uuid4())
STORE = "ST-01XF3"
BASE = "/api/v1/resolutions"
STAFF = f"{BASE}/{TICKET}/staff-update"
VERIFY = f"{BASE}/{TICKET}/manager-verify"
SUBMIT = "/api/v1/feedback/submit"


def queue(role, store=STORE, status="open", conflict=False):
    row = dict(id=TICKET, store_id=STORE, feedback_id="FB-1", status=status,
               updated_at="2026-01-01T00:00:00Z")
    def handler(req):
        path = req.url.path
        params = req.url.params
        if path == "/auth/v1/user":
            return httpx.Response(200, json={"id": USER})
        if path == "/rest/v1/profiles":
            assert params["id"] == "eq." + USER
            return httpx.Response(200, json=[dict(id=USER, role=role, store_id=store, account_status="active",
                created_at=row["updated_at"], updated_at=row["updated_at"])])
        if path == "/rest/v1/stores":
            return httpx.Response(200, json=[{"store_id": STORE}])
        if path == "/rest/v1/rpc/submit_storepulse_feedback":
            body = json.loads(req.content)
            assert body["p_submitter"] == USER and body["p_store"] == STORE
            assert body["p_prediction"]["severity"] == "high"
            return httpx.Response(200, json={"id": TICKET, "status": "open"})
        if path == "/rest/v1/classified_feedback":
            return httpx.Response(200, json=[])
        assert path == "/rest/v1/issue_resolutions"
        if role in ("user", "customer"):
            assert params["submitted_by"] == "eq." + USER
            assert "staff_note" not in params["select"]
        elif store:
            assert params["store_id"] == "eq." + store
            if store != STORE:
                return httpx.Response(200, json=[])
        else:
            assert role == "manager" and "store_id" not in params
        if req.method == "PATCH":
            assert params["status"] == "eq." + status
            assert params["updated_at"] == "eq." + row["updated_at"]
            if conflict:
                return httpx.Response(200, json=[])
            return httpx.Response(200, json=[{**row, **json.loads(req.content)}])
        return httpx.Response(200, json=[row])

    config = Settings(_env_file=None, supabase_url="https://example.invalid",
                      supabase_anon_key="public-test", supabase_secret_key="server-test")
    return TestClient(create_app(config, httpx.MockTransport(handler)),
                      headers={"Authorization": "Bearer test"})


@pytest.mark.parametrize("role,path", [("customer", STAFF), ("user", VERIFY),
                                       ("staff", VERIFY), ("customer", VERIFY)])
def test_wrong_role(role, path):
    with queue(role) as client:
        assert client.patch(path, json={"status": "solved" if path == VERIFY else "in_progress"}).status_code == 403


@pytest.mark.parametrize("role,store", [("customer", None), ("user", None),
                                        ("staff", STORE), ("manager", STORE)])
def test_list_scope(role, store):
    with queue(role, store) as client:
        assert client.get(BASE+"?status=open").status_code == 200


def test_scope_and_conflicts():
    with queue("staff", None) as client:
        assert client.get(BASE).status_code == 403
    with queue("manager", "ST-OTHER") as client:
        assert client.patch(VERIFY, json={"status":"solved"}).status_code == 404
    with queue("staff", conflict=True) as client:
        assert client.patch(STAFF, json={"status":"in_progress"}).status_code == 409
    with queue("manager") as client:
        assert client.patch(VERIFY, json={"status":"solved"}).status_code == 409


@pytest.mark.parametrize("status", ["open", "in_progress", "reopened"])
def test_staff(status):
    with queue("staff", status=status) as client:
        assert client.patch(STAFF, json={"status":"solved"}).status_code == 422
        assert client.patch(STAFF, json={"status":"pending_verification"}).status_code == 422
        data = client.patch(STAFF, json={"status":"in_progress"}).json()["data"]
        assert data["assigned_staff_id"] == USER and data["resolved_at"] is None
        data = client.patch(STAFF, json={"status":"pending_verification","staff_note":"Fixed"}).json()["data"]
        assert data["staff_note"] == "Fixed" and data["resolved_at"]


@pytest.mark.parametrize("outcome", ["solved", "reopened"])
def test_manager(outcome):
    with queue("manager", status="pending_verification") as client:
        data = client.patch(VERIFY, json={"status":outcome,"manager_note":"Reviewed"}).json()["data"]
        assert data["status"] == outcome and data["verified_by_manager_id"] == USER
        assert data["verified_at"] and data["manager_note"] == "Reviewed"


def test_submission(monkeypatch):
    body = dict(store_id=STORE, channel="in_app", feedback_text="Checkout queue")
    with queue("customer", None) as client:
        assert client.post(SUBMIT, json={**body,"role":"manager"}).status_code == 422
        assert client.post(SUBMIT, json={**body,"channel":"staff_shift_note"}).status_code == 403
        monkeypatch.setattr(client.app.state.ml_service, "classify_feedback",
                            lambda text: ({"severity":"high"}, text.lower()))
        assert client.post(SUBMIT, json=body).status_code == 201
    with queue("staff","ST-OTHER") as client:
        assert client.post(SUBMIT, json=body).status_code == 403


def test_closed_and_anonymous():
    with queue("staff",status="solved") as client:
        assert client.patch(STAFF,json={"status":"in_progress"}).status_code == 409
        client.headers.clear()
        assert client.get(BASE).status_code == 401



def test_pending_cannot_be_edited_by_staff():
    with queue("staff", status="pending_verification") as client:
        assert client.patch(STAFF, json={"status": "in_progress"}).status_code == 409


def test_manager_can_record_progress():
    with queue("manager", STORE) as client:
        assert client.patch(STAFF, json={"status": "in_progress"}).status_code == 200


def test_change_wakes_store_and_owner_only():
    from uuid import UUID
    from app.core.workflow import Actor
    from app.services.queue_events import QueueEvents

    updates = QueueEvents()
    events = [updates.snapshot(Actor(UUID(USER), role, store))[1] for role, store in (
        ("customer", None), ("staff", STORE), ("manager", STORE),
        ("manager", None), ("staff", "ST-OTHER")
    )]
    other = updates.snapshot(Actor(uuid4(), "customer", None))[1]
    updates.notify(STORE, USER)
    assert [event.is_set() for event in events] == [True, True, True, False, False]
    assert not other.is_set()


@pytest.mark.parametrize("role", ["manager", "staff"])
def test_unassigned_workers_have_no_global_access(role):
    with queue(role, None) as client:
        assert client.get(BASE).status_code == 403
        assert client.patch(STAFF, json={"status":"in_progress"}).status_code == 403
        assert client.patch(VERIFY, json={"status":"solved"}).status_code == 403


@pytest.mark.parametrize("role", ["customer", "user", "staff"])
def test_dashboard_is_manager_or_owner_only(role):
    with queue(role) as client:
        for path in ("overview", "feedback", "breakdown", "emerging", "actions", "escalations"):
            assert client.get("/api/v1/" + path).status_code == 403
        assert client.post("/api/v1/ml/predict",json={"text":"checkout delay"}).status_code == 403


def test_owner_has_dashboard_access_but_not_manager_exclusive_routes():
    store_selects = []

    def handler(req):
        path = req.url.path
        if path == "/auth/v1/user":
            return httpx.Response(200, json={"id": USER})
        if path == "/rest/v1/profiles":
            return httpx.Response(200, json=[dict(
                id=USER, role="admin", store_id=None, account_status="active",
                created_at="2026-01-01T00:00:00Z", updated_at="2026-01-01T00:00:00Z",
            )])
        if path == "/rest/v1/stores":
            store_selects.append(req.url.params.get("select"))
            return httpx.Response(200, json=[{"store_id": STORE, "store_name": "Store", "region": "South"}])
        if path in (
            "/rest/v1/classified_feedback",
            "/rest/v1/emerging_flags",
            "/rest/v1/issue_taxonomy",
            "/rest/v1/week_calendar",
        ):
            headers = {"content-range": "0-0/0"} if req.method == "HEAD" else {}
            return httpx.Response(200, json=[], headers=headers)
        raise AssertionError(f"Unexpected path: {path}")

    settings = Settings(_env_file=None, supabase_url="https://example.invalid",
                        supabase_anon_key="test", supabase_secret_key="test")
    with TestClient(create_app(settings, httpx.MockTransport(handler)),
                    headers={"Authorization": "Bearer test"}) as client:
        for path in ("overview", "feedback", "breakdown", "emerging", "actions", "escalations", "taxonomy", "weeks", "weekly-report", "stores"):
            assert client.get("/api/v1/" + path).status_code == 200
        assert any("region" in (sel or "") for sel in store_selects)
        assert client.get("/api/v1/team/pending-staff").status_code == 403
        assert client.patch(f"/api/v1/team/{uuid4()}/review", json={"account_status": "active"}).status_code == 403
        assert client.get(BASE).status_code == 403
        assert client.post(SUBMIT, json={"store_id": STORE, "channel": "in_app", "feedback_text": "Long wait"}).status_code == 403
        assert client.patch(STAFF, json={"status": "in_progress"}).status_code == 403
        assert client.patch(VERIFY, json={"status": "solved"}).status_code == 403


def test_failed_classification_never_calls_submit_rpc(monkeypatch):
    with queue("customer", None) as client:
        def unavailable(text):
            raise ImportError
        monkeypatch.setattr(client.app.state.ml_service, "classify_feedback", unavailable)
        response = client.post(SUBMIT, json={"store_id":STORE,"channel":"in_app","feedback_text":"Long wait"})
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "ml_unavailable"
