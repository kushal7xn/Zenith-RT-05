import json
import shutil
import tempfile
import unittest
from pathlib import Path
from uuid import UUID

import httpx
import joblib
import numpy as np

from app.core.priority import priority_score, safety_override

from app.core.config import Settings
from app.main import create_app

USER_ID = "2b8a7539-6a78-4d58-ae1d-32d39be1c328"
ACCESS_TOKEN = "test-user-access-token"
PROFILE = {
    "id": USER_ID,
    "full_name": "Store Operator",
    "email": "operator@example.com",
    "avatar_url": None,
    "role": "manager",
    "store_id": "ST-01XF3",
    "account_status": "active",
    "created_at": "2026-01-01T00:00:00Z",
    "updated_at": "2026-01-01T00:00:00Z",
}


class ConstantTextClassifier:
    def __init__(self, label: str | int) -> None:
        self.label = label

    def predict(self, texts) -> np.ndarray:
        return np.asarray([self.label] * len(texts))

    def predict_proba(self, texts) -> np.ndarray:
        return np.ones((len(texts), 1))


class MulticlassMarginClassifier:
    def predict(self, texts) -> np.ndarray:
        return np.asarray(["IT10"] * len(texts))

    def decision_function(self, texts) -> np.ndarray:
        return np.tile(np.asarray([[0.0, 1.0, 2.0]]), (len(texts), 1))


class BinaryMarginClassifier:
    def predict(self, texts) -> np.ndarray:
        return np.asarray(["high"] * len(texts))

    def decision_function(self, texts) -> np.ndarray:
        return np.asarray([2.0] * len(texts))


class FastAPITests(unittest.IsolatedAsyncioTestCase):
    def test_priority_formula_and_safety_override(self) -> None:
        score = priority_score(1.0, 0.0, 0.0, 0.0)
        self.assertEqual(score, 0.35)
        self.assertTrue(safety_override("IT10"))
        self.assertFalse(safety_override("IT01"))

    def test_settings_support_supabase_key_aliases(self) -> None:
        publishable = Settings(
            supabase_url="https://project.supabase.co",
            supabase_publishable_key="publishable",
            supabase_secret_key="secret",
        )
        self.assertTrue(publishable.supabase_user_key.get_secret_value() == "publishable")
        self.assertTrue(publishable.supabase_admin_key.get_secret_value() == "secret")

        legacy = Settings(
            supabase_url="https://project.supabase.co",
            supabase_anon_key="anon",
            supabase_secret_key="",
            supabase_service_role_key="service-role",
        )
        self.assertTrue(legacy.supabase_user_key.get_secret_value() == "anon")
        self.assertTrue(legacy.supabase_admin_key.get_secret_value() == "service-role")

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
        settings: Settings | None = None,
    ) -> httpx.Response:
        settings = settings or Settings(
            _env_file=None, supabase_secret_key="sb_secret_test", ml_engine_dir=Path("missing-fixture"),
            supabase_url="https://project.supabase.co",
            supabase_anon_key="test-anon-key",
        )
        def with_profile(request):
            if request.url.path == "/rest/v1/profiles" and request.method == "GET" and not (
                path == "/api/v1/profile" and method == "GET"
            ):
                return httpx.Response(200, json=[PROFILE])
            return handler(request)

        app = create_app(settings=settings, transport=httpx.MockTransport(with_profile))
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
            "/api/v1/live",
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

    async def test_live_health_reports_exact_counts_for_all_seven_tables(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.method, "HEAD")
            return httpx.Response(
                200,
                headers={"content-range": "*/12"},
            )

        response = await self.request_app(handler, "GET", "/api/v1/health")
        self.assertEqual(response.status_code, 200)
        tables = response.json()["data"]["tables"]
        self.assertEqual(len(tables), 7)
        self.assertEqual(tables["classified_feedback"], {"status": "ok", "count": 12})
        self.assertEqual(tables["emerging_flags"], {"status": "ok", "count": 12})

    async def test_live_health_uses_admin_key_for_anonymous_probes(self) -> None:
        settings = Settings(
            supabase_url="https://project.supabase.co",
            supabase_anon_key="test-anon-key",
            supabase_secret_key="test-secret-key",
        )

        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.headers["apikey"], "test-secret-key")
            self.assertEqual(
                request.headers["authorization"],
                "Bearer test-secret-key",
            )
            return httpx.Response(200, headers={"content-range": "*/3"})

        response = await self.request_app(
            handler,
            "GET",
            "/health",
            settings=settings,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["data"]["tables"]["stores"],
            {"status": "ok", "count": 3},
        )

    async def test_live_health_does_not_fall_back_to_user_key(self) -> None:
        settings = Settings(
            supabase_url="https://project.supabase.co",
            supabase_anon_key="test-anon-key",
            supabase_secret_key="",
            supabase_service_role_key="",
        )
        response = await self.request_app(
            lambda _: self.fail("Health without an admin key must not call Supabase."),
            "GET",
            "/health",
            settings=settings,
        )
        self.assertEqual(response.status_code, 200)
        tables = response.json()["data"]["tables"]
        self.assertEqual(len(tables), 7)
        self.assertTrue(
            all(
                table == {"status": "admin_key_missing", "count": None}
                for table in tables.values()
            )
        )

    async def test_live_health_uses_verified_user_token_when_supplied(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/auth/v1/user":
                self.assertEqual(request.headers["authorization"], f"Bearer {ACCESS_TOKEN}")
                return httpx.Response(200, json={"id": USER_ID})
            self.assertEqual(request.method, "HEAD")
            self.assertNotIn("authorization", request.headers)
            self.assertEqual(request.headers["apikey"], "sb_secret_test")
            return httpx.Response(200, headers={"content-range": "*/3"})

        response = await self.request_app(
            handler,
            "GET",
            "/health",
            headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["tables"]["feedback"]["count"], 3)

    async def test_dashboard_endpoints_require_supabase_auth(self) -> None:
        response = await self.request_app(
            lambda _: self.fail("Unauthenticated dashboard request must not query Supabase."),
            "GET",
            "/api/v1/overview",
        )
        self.assertEqual(response.status_code, 401)

    async def test_feedback_feed_applies_filters_and_paginates_in_postgrest(self) -> None:
        feedback = {
            "feedback_id": "FB-42",
            "channel": "app",
            "created_at": "2026-12-01T00:00:00Z",
            "store_id": None,
            "rating": 1,
            "text": "Fridge not cooling",
            "clean_text": "fridge not cooling",
            "issue_type_id": "IT10",
            "issue_type": "Refrigeration",
            "department": "Store Ops",
            "severity": "critical",
            "actionable": 1,
            "confidence": 0.9,
            "safety_flag": True,
            "escalate": True,
        }

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/auth/v1/user":
                return httpx.Response(200, json={"id": USER_ID})
            if request.method == "HEAD":
                self.assertEqual(request.url.params["channel"], "eq.app")
                self.assertEqual(request.url.params["safety_flag"], "eq.true")
                self.assertEqual(request.url.params["issue_type_id"], "eq.IT10")
                return httpx.Response(200, headers={"content-range": "*/1"})
            if request.url.path.endswith("/classified_feedback"):
                self.assertEqual(request.url.params["limit"], "10")
                self.assertEqual(request.url.params["offset"], "20")
                return httpx.Response(200, json=[feedback])
            return httpx.Response(200, json=[])

        response = await self.request_app(
            handler,
            "GET",
            "/api/v1/feedback?channel=app&safety_flag=true&issue_type_id=IT10&limit=10&offset=20",
            headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
            json_body=None,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["total"], 1)
        self.assertEqual(response.json()["data"]["items"][0]["feedback_id"], "FB-42")

    async def test_pipeline_ingest_rejects_missing_key(self) -> None:
        settings = Settings(
            supabase_url="https://project.supabase.co",
            supabase_anon_key="test-anon-key",
            pipeline_ingest_key="test-pipeline-key",
        )
        response = await self.request_app(
            lambda _: self.fail("Rejected pipeline requests must not reach Supabase."),
            "POST",
            "/api/pipeline/ingest",
            json_body={
                "records": [{
                    "feedback_id": "FB-1",
                    "issue_type_id": "IT10",
                    "severity": "critical",
                    "actionable": 1,
                    "safety_flag": True,
                }]
            },
            settings=settings,
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "unauthorized")

    async def test_pipeline_ingest_rejects_bad_payload(self) -> None:
        settings = Settings(
            supabase_url="https://project.supabase.co",
            supabase_anon_key="test-anon-key",
            pipeline_ingest_key="test-pipeline-key",
        )
        response = await self.request_app(
            lambda _: self.fail("Invalid payload must not reach Supabase."),
            "POST",
            "/api/pipeline/ingest",
            headers={"X-Pipeline-Key": "test-pipeline-key"},
            json_body={"records": [{"feedback_id": "", "issue_type_id": "IT10", "severity": "urgent", "actionable": 2}]},
            settings=settings,
        )
        self.assertEqual(response.status_code, 422)

    async def test_ml_status_reports_missing_assets_without_exposing_paths(self) -> None:
        response = await self.request_app(
            lambda _: self.fail("ML readiness must not call Supabase."),
            "GET",
            "/api/v1/ml/status",
            settings=Settings(_env_file=None, supabase_url="https://project.supabase.co", ml_engine_dir=Path("missing-fixture")),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["data"]["ready"])
        self.assertIn(
            "models/issue.joblib",
            response.json()["data"]["missing_assets"],
        )
        self.assertNotIn("C:\\", response.text)

    async def test_ml_prediction_requires_bearer_token(self) -> None:
        response = await self.request_app(
            lambda _: self.fail("Missing token must not call Supabase."),
            "POST",
            "/api/v1/ml/predict",
            json_body={"text": "Freezer is not cooling."},
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "unauthorized")

    async def test_ml_prediction_reports_missing_model_assets(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.url.path, "/auth/v1/user")
            return httpx.Response(200, json={"id": USER_ID})

        response = await self.request_app(
            handler,
            "POST",
            "/api/v1/ml/predict",
            headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
            json_body={"text": "Freezer is not cooling."},
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "ml_unavailable")
        self.assertNotIn("C:\\", response.text)

    async def test_ml_prediction_uses_models_and_routes_safety_issues(self) -> None:
        workspace_root = Path(__file__).resolve().parents[3]
        source_engine = workspace_root / "ai"
        if not source_engine.is_dir():
            self.skipTest("AI fixture directory is not present; ML artifacts are deferred.")
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            engine_dir = root / "ai"
            model_dir = engine_dir / "models"
            data_dir = root / "data"
            model_dir.mkdir(parents=True)
            data_dir.mkdir()
            for name in ("preprocessing.py", "department_router.py", "predict.py", "linear_text_model.py"):
                shutil.copy2(source_engine / name, engine_dir / name)
            (data_dir / "issue_taxonomy.csv").write_text(
                "issue_type_id,issue_type,owner_function\n"
                "IT10,Refrigeration failure,Store Ops\n",
                encoding="utf-8",
            )
            models = {
                "issue": MulticlassMarginClassifier(),
                "severity": BinaryMarginClassifier(),
                "actionable": ConstantTextClassifier(1),
            }
            for name, model in models.items():
                joblib.dump(
                    model,
                    model_dir / f"{name}.joblib",
                )

            settings = Settings(
                supabase_url="https://project.supabase.co",
                supabase_anon_key="test-anon-key",
                ml_engine_dir=engine_dir,
            )

            def handler(request: httpx.Request) -> httpx.Response:
                self.assertEqual(request.url.path, "/auth/v1/user")
                return httpx.Response(200, json={"id": USER_ID})

            response = await self.request_app(
                handler,
                "POST",
                "/api/v1/ml/predict",
                headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
                json_body={"text": "Freezer is not cooling."},
                settings=settings,
            )

        self.assertEqual(response.status_code, 200)
        prediction = response.json()["data"]
        self.assertEqual(prediction["issue_type_id"], "IT10")
        self.assertEqual(prediction["department"], "Store Ops")
        self.assertEqual(prediction["severity"], "high")
        self.assertTrue(prediction["actionable"])
        self.assertTrue(prediction["safety_flag"])
        self.assertTrue(prediction["escalate"])
        self.assertAlmostEqual(prediction["issue_confidence"], 0.6652409558)
        self.assertAlmostEqual(prediction["severity_confidence"], 0.8807970779)

    async def test_ml_prediction_enforces_severity_floor_and_non_issue_rule(self) -> None:
        workspace_root = Path(__file__).resolve().parents[3]
        source_engine = workspace_root / "ai"
        if not source_engine.is_dir():
            self.skipTest("AI fixture directory is not present; ML artifacts are deferred.")
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            engine_dir = root / "ai"
            model_dir = engine_dir / "models"
            data_dir = root / "data"
            model_dir.mkdir(parents=True)
            data_dir.mkdir()
            for name in ("preprocessing.py", "department_router.py", "predict.py", "linear_text_model.py"):
                shutil.copy2(source_engine / name, engine_dir / name)
            (data_dir / "issue_taxonomy.csv").write_text(
                "issue_type_id,issue_type,owner_function,policy_severity_floor\n"
                "IT27,Payment failure,Digital,medium\n"
                "NI02,General comment,None (not actionable),low\n",
                encoding="utf-8",
            )
            cases = [
                ("IT27", "low", 1, "medium", True),
                ("NI02", "low", 1, "low", False),
            ]
            for issue_id, raw_sev, raw_act, expected_sev, expected_act in cases:
                for name, model in {
                    "issue": ConstantTextClassifier(issue_id),
                    "severity": ConstantTextClassifier(raw_sev),
                    "actionable": ConstantTextClassifier(raw_act),
                }.items():
                    joblib.dump(model, model_dir / f"{name}.joblib")
                settings = Settings(
                    supabase_url="https://project.supabase.co",
                    supabase_anon_key="test-anon-key",
                    ml_engine_dir=engine_dir,
                )

                def handler(request: httpx.Request) -> httpx.Response:
                    return httpx.Response(200, json={"id": USER_ID})

                response = await self.request_app(
                    handler,
                    "POST",
                    "/api/v1/ml/predict",
                    headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
                    json_body={"text": "Sample feedback text."},
                    settings=settings,
                )
                self.assertEqual(response.status_code, 200)
                prediction = response.json()["data"]
                self.assertEqual(prediction["issue_type_id"], issue_id)
                self.assertEqual(prediction["severity"], expected_sev)
                self.assertEqual(prediction["actionable"], expected_act)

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
