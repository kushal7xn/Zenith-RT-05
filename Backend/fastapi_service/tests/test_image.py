from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

USER = str(uuid4())


def image_client(role: str = "customer", status: str = "active", store_id: str | None = None):
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/auth/v1/user":
            return httpx.Response(200, json={"id": USER})
        if req.url.path == "/rest/v1/profiles":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": USER,
                        "role": role,
                        "store_id": store_id,
                        "account_status": status,
                        "created_at": "2026-01-01T00:00:00Z",
                        "updated_at": "2026-01-01T00:00:00Z",
                    }
                ],
            )
        raise AssertionError(f"Unexpected path: {req.url.path}")

    settings = Settings(
        _env_file=None,
        supabase_url="https://example.invalid",
        supabase_anon_key="test",
        supabase_secret_key="test",
    )
    return TestClient(
        create_app(settings, httpx.MockTransport(handler)),
        headers={"Authorization": "Bearer test"},
    )


def test_image_requires_auth():
    with image_client() as client:
        del client.headers["Authorization"]
        res = client.post(
            "/api/v1/image/classify",
            files={"file": ("photo.png", b"abc", "image/png")},
        )
        assert res.status_code == 401


def test_image_rejects_bad_extension_and_empty_file():
    with image_client() as client:
        bad = client.post(
            "/api/v1/image/classify",
            files={"file": ("notes.txt", b"hello", "text/plain")},
        )
        assert bad.status_code == 422
        assert bad.json()["error"]["code"] == "invalid_image_type"

        empty = client.post(
            "/api/v1/image/classify",
            files={"file": ("photo.png", b"", "image/png")},
        )
        assert empty.status_code == 422
        assert empty.json()["error"]["code"] == "empty_image"


def test_image_classifies_and_cleans_up_temp_file(monkeypatch):
    from pathlib import Path
    import app.api.routes.image as image_route

    seen_paths: list[str] = []

    def fake_predict(ai_dir, *, image_path, text, metadata):
        seen_paths.append(image_path)
        assert Path(image_path).exists()
        assert text == "Freezer leaking water"
        assert metadata["store_id"] == "ST-01XF3"
        return {
            "success": True,
            "input_type": "text_and_image",
            "final_prediction": {
                "issue_type_id": "IT10",
                "issue_type": "Refrigeration / cold-chain failure",
                "department": "Store Ops",
                "severity": "high",
                "actionable": True,
                "safety_flag": True,
                "escalate": True,
                "decision_source": "text_and_image_agree",
            },
            "image_prediction": {
                "predicted_label": "Broken refrigerator",
                "mapped_issue_type_id": "IT10",
                "relative_score": 0.62,
                "is_rejected": False,
                "is_out_of_domain": False,
            },
            "review_required": True,
            "review_reason": "Visual evidence cannot verify internal temperature.",
            "processing_status": "needs_review",
            "warnings": [],
        }

    monkeypatch.setattr(image_route, "_run_unified_predict", fake_predict)

    with image_client() as client:
        res = client.post(
            "/api/v1/image/classify",
            files={"file": ("fridge.jpg", b"\xff\xd8\xff\xe0", "image/jpeg")},
            data={"text": "Freezer leaking water", "store_id": "ST-01XF3", "channel": "in_app"},
        )
    assert res.status_code == 200
    body = res.json()["data"]
    assert body["input_type"] == "text_and_image"
    assert body["review_required"] is True
    assert len(seen_paths) == 1
    assert not Path(seen_paths[0]).exists()


@pytest.mark.parametrize("role", ["customer", "manager"])
def test_image_upload_checks_submitter_scope_and_uploads(role):
    other_user = str(uuid4())
    uploaded = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/auth/v1/user":
            return httpx.Response(200, json={"id": USER})
        if req.url.path == "/rest/v1/profiles":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": USER,
                        "role": role,
                        "store_id": "ST-01XF3" if role == "manager" else None,
                        "account_status": "active",
                        "created_at": "2026-01-01T00:00:00Z",
                        "updated_at": "2026-01-01T00:00:00Z",
                    }
                ],
            )
        if req.url.path == "/rest/v1/issue_resolutions":
            fid = req.url.params["feedback_id"]
            owner = USER if fid == "eq.FB-OWN1" else other_user
            return httpx.Response(
                200,
                json=[{"feedback_id": fid[3:], "store_id": "ST-OTHER" if role == "manager" and owner != USER else "ST-01XF3", "submitted_by": owner}],
            )
        if req.url.path == "/storage/v1/object/feedback-images/items/FB-OWN1":
            uploaded.append(req.content)
            return httpx.Response(200, json={"Key": "feedback-images/items/FB-OWN1"})
        if req.url.path == "/storage/v1/object/sign/feedback-images":
            return httpx.Response(
                200,
                json=[{"signedURL": "/object/sign/feedback-images/items/FB-OWN1?token=abc"}],
            )
        raise AssertionError(f"Unexpected path: {req.url.path}")

    settings = Settings(
        _env_file=None,
        supabase_url="https://example.invalid",
        supabase_anon_key="test",
        supabase_secret_key="test",
    )
    with TestClient(
        create_app(settings, httpx.MockTransport(handler)),
        headers={"Authorization": "Bearer test"},
    ) as client:
        denied = client.post(
            "/api/v1/image/upload/FB-OTHER1",
            files={"file": ("food.jpg", b"\xff\xd8\xff\xe0", "image/jpeg")},
        )
        assert denied.status_code == 403

        ok = client.post(
            "/api/v1/image/upload/FB-OWN1",
            files={"file": ("food.jpg", b"\xff\xd8\xff\xe0", "image/jpeg")},
        )
        assert ok.status_code == 201
        data = ok.json()["data"]
        assert data["feedback_id"] == "FB-OWN1"
        assert "feedback-images/items/FB-OWN1" in data["image_url"]
        assert len(uploaded) == 1

