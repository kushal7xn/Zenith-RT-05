import asyncio
import json
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.triage import suggest, triage
from app.services.voice_service import VoiceService

URL = "/api/v1/executive-summary"


def test_translation_rating_and_safety():
    row = dict(text="great service", translated_text="wrong bill", rating="1")
    assert triage(row)["category"] == "Billing"
    assert triage(row)["urgency"] == "High"
    assert triage(row)["sentiment"] == "Negative"
    assert triage(dict(text="excellent service", safety_flag=True))["urgency"] == "High"


@pytest.mark.parametrize("configured,valid", [(False, False), (True, False), (True, True)])
def test_provider_and_fallback(configured, valid):
    row = dict(feedback_id=str(uuid4()), store_id="A", text="original", translated_text="late courier")

    def handler(req):
        assert configured and json.loads(req.content)["messages"][-1]["content"] == "late courier"
        item = dict(category="Delivery", urgency="Medium", sentiment="Negative",
                    recommended_action="Call the courier.")
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(item) if valid else "{}"}}]})

    async def run():
        settings = Settings(_env_file=None, groq_api_key="test" if configured else None,
                            supabase_url="https://example.invalid", supabase_anon_key="test")
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await suggest(VoiceService(client, settings), row)

    result = asyncio.run(run())
    assert result["provider"] == ("groq" if valid else "rules")
    assert result == triage(row)


@pytest.mark.parametrize("role,status,query,expected", [
    ("manager", "active", "", 200), ("admin", "active", "", 200),
    ("manager", "active", "?store_id=OTHER", 403), ("customer", "active", "", 403),
    ("staff", "active", "", 403), ("manager", "pending", "", 403), ("admin", "rejected", "", 403),
])
def test_summary(role, status, query, expected):
    uid = str(uuid4())

    def handler(req):
        path = req.url.path
        if path == "/auth/v1/user":
            return httpx.Response(200, json={"id": uid})
        if path == "/rest/v1/profiles":
            return httpx.Response(200, json=[dict(
                id=uid, role=role, account_status=status, store_id="ST-01XF3",
                created_at="2026-01-01T00:00:00Z", updated_at="2026-01-01T00:00:00Z",
            )])
        assert expected == 200
        assert req.url.params.get("store_id") == ("eq.ST-01XF3" if role == "manager" else None)
        row = dict(store_id="ST-01XF3", feedback_id="FB-1")
        if path.endswith("/issue_resolutions"):
            return httpx.Response(200, json=[dict(row, id="1", status="open")])
        assert path.endswith("/classified_feedback")
        return httpx.Response(200, json=[dict(row, input_mode="voice", source_language="te",
                                              translated_text="expired product", text="private detail")])

    settings = Settings(_env_file=None, supabase_url="https://example.invalid",
                        supabase_anon_key="test", supabase_secret_key="test")
    with TestClient(create_app(settings, httpx.MockTransport(handler))) as client:
        res = client.get(URL + query, headers={"Authorization": "Bearer test-user"})
    assert res.status_code == expected
    if expected == 200:
        assert "private detail" not in res.text
        report = res.json()["data"]
        assert report["status_counts"] == {"open": 1}
        assert report["languages"] == {"te": 1}
        assert report["input_modes"] == {"voice": 1, "text": 0}
        assert report["average_urgency"] == 3
        assert report["top_categories"] == {"Product": 1}
