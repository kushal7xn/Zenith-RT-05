import json
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.voice_service import MAX_BYTES

USER, TICKET = str(uuid4()), str(uuid4())
STORE = "ST-01XF3"
BASE = "/api/v1/voice/"
AUDIO = BASE + "transcribe-and-translate"
TEXT = BASE + "translate-text"
WEBM = b"\x1aE\xdf\xa3test"
META = dict(input_mode="voice", source_language="hi", original_transcript="दूध खराब है",
            translated_text="The milk is spoiled.")


def portal(role="customer", status="active", key=True, unavailable=False, groq=True, secondary=False):
    def handler(req):
        if req.url.host in {"api.openai.com", "api.groq.com"}:
            assert req.url.host == ("api.groq.com" if groq else "api.openai.com")
            prefix = "/openai/v1" if groq else "/v1"
            assert req.headers["authorization"] == ("Bearer groq-test" if groq else "Bearer openai-test")
            assert key and status == "active"
            if unavailable:
                return httpx.Response(429)
            if req.url.path == prefix + "/audio/transcriptions":
                model = b"whisper-large-v3" if groq else b"gpt-transcribe"
                assert b"\r\n" + model + b"\r\n" in req.content
                return httpx.Response(200, json={"text": META["original_transcript"]})
            assert req.url.path == prefix + "/chat/completions"
            assert json.loads(req.content)["model"] == ("openai/gpt-oss-20b" if groq else "gpt-4.1-mini")
            messages = json.loads(req.content)["messages"]
            if "recommended_action" in messages[0]["content"]:
                assert messages[1]["content"] == META["translated_text"]
                suggestion = dict(category="Product", urgency="High", sentiment="Negative",
                                  recommended_action="Inspect the milk batch.")
                return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(suggestion)}}]})
            assert messages[1]["content"] == META["original_transcript"]
            return httpx.Response(200, json={"choices":[{"message":{"content":json.dumps(META)}}]})
        path = req.url.path
        if path == "/auth/v1/user":
            return httpx.Response(200, json={"id":USER})
        if path == "/rest/v1/profiles":
            return httpx.Response(200, json=[dict(id=USER, role=role, store_id=STORE, account_status=status,
                created_at="2026-01-01T00:00:00Z",updated_at="2026-01-01T00:00:00Z")])
        if path == "/storage/v1/object/list/feedback-images":
            return httpx.Response(200, json=[])
        if path == "/rest/v1/stores":
            return httpx.Response(200, json=[{"store_id":STORE}])
        if path == "/rest/v1/rpc/submit_storepulse_voice":
            body = json.loads(req.content)
            assert body["p_submitter"] == USER and body["p_text"] == META["translated_text"]
            assert META.items() <= body["p_prediction"].items()
            return httpx.Response(200, json={"id": TICKET, "status":"open"})
        if path == "/rest/v1/classified_feedback":
            assert "original_transcript" in req.url.params["select"]
            return httpx.Response(200, json=[dict(feedback_id="FB-1",store_id=STORE,**META)])
        assert path == "/rest/v1/issue_resolutions"
        row = dict(id=TICKET, feedback_id="FB-1",store_id=STORE,status="in_progress",updated_at="2026-01-01T00:00:00Z")
        if req.method == "PATCH":
            changes = json.loads(req.content)
            assert META.items() <= changes.items()
            row.update(changes)
        elif role == "customer":
            assert "original_transcript" not in req.url.params["select"]
        else:
            row.update(META)
        return httpx.Response(200,json=[row])

    settings = Settings(_env_file=None,supabase_url="https://example.invalid",supabase_anon_key="test",
                        supabase_secret_key="test",
                        groq_api_key="groq-test" if key and groq else " ",
                        openai_api_key="openai-test" if key and (secondary or not groq) else None,
                        groq_translation_model="openai/gpt-oss-20b", openai_translation_model="gpt-4.1-mini")
    return TestClient(create_app(settings,httpx.MockTransport(handler)),headers={"Authorization":"Bearer test"})


def upload(client, content=WEBM, mime="audio/webm;codecs=opus"):
    return client.post(AUDIO, files={"file":("voice",content,mime)}, data={"source_language":"auto"})


@pytest.mark.parametrize("role", ["customer","staff","manager","admin"])
def test_transcription(role):
    with portal(role) as c:
        data = upload(c).json()["data"]
        assert data == {**{k:v for k,v in META.items() if k!="input_mode"},"target_language":"en","provider":"groq"}
        assert c.post(TEXT,json={"text":META["original_transcript"]}).status_code == 200


@pytest.mark.parametrize("groq,expected", [(True, "groq"), (False, "openai")])
def test_provider_precedence(groq, expected):
    with portal(groq=groq, secondary=True) as c:
        assert upload(c).json()["data"]["provider"] == expected
        result = c.post(TEXT, json={"text": META["original_transcript"]})
        assert result.json()["data"]["provider"] == expected


def test_groq_failure_does_not_send_audio_to_secondary():
    with portal(secondary=True, unavailable=True) as c:
        assert upload(c).status_code == 503


def test_validation():
    with portal() as c:
        assert upload(c,b"1234ftypmp42","audio/mp4").status_code == 200
        assert upload(c,WEBM+b"x"*MAX_BYTES).status_code == 413
        assert upload(c,WEBM+b"x"*(MAX_BYTES+100000)).status_code == 413
        assert upload(c,mime="application/octet-stream").status_code == 415
        assert upload(c,b"not audio").status_code == 415
        assert c.post(TEXT,json={"text":"hello","target_language":"auto"}).status_code == 422
        c.headers.clear()
        assert upload(c).status_code == 401


@pytest.mark.parametrize("status",["pending","rejected"])
def test_inactive(status):
    with portal("staff",status) as c:
        assert upload(c).status_code == c.post(TEXT,json={"text":"hello"}).status_code == 403


@pytest.mark.parametrize("key",[True,False])
def test_fallback(key):
    with portal(key=key,unavailable=True) as c:
        assert upload(c).status_code == 503
        assert c.post(TEXT,json={"text":"hello"}).status_code == 503


def test_voice_submission_and_private_resolution(monkeypatch):
    with portal() as c:
        def classify(text):
            assert text == META["translated_text"]
            return {"severity":"high"},text.lower()
        monkeypatch.setattr(c.app.state.ml_service,"classify_feedback",classify)
        body = dict(store_id=STORE,channel="in_app",feedback_text=META["translated_text"],**META)
        r = c.post("/api/v1/feedback/submit",json=body)
        assert r.status_code == 201 and META.items() <= r.json()["data"].items()
        assert r.json()["data"]["triage"]["provider"] == "groq"
        assert c.post("/api/v1/feedback/submit",json={**body,"feedback_text":"other"}).status_code == 422
        item = c.get("/api/v1/resolutions").json()["data"]["items"][0]
        assert "original_transcript" not in item and META.items() <= item["feedback"].items()
    with portal("staff") as c:
        r = c.patch(f"/api/v1/resolutions/{TICKET}/staff-update",
                    json=dict(status="pending_verification",staff_note=META["translated_text"],**META))
        assert META.items() <= r.json()["data"].items()
    with portal("manager") as c:
        item = c.get("/api/v1/resolutions").json()["data"]["items"][0]
        assert META.items() <= item.items() and META.items() <= item["feedback"].items()

