"""Automated verification suite for the Member 1 AI/ML pipeline in FULL_CODE_work."""

from __future__ import annotations

import json
import py_compile
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE if (HERE / "data").is_dir() else HERE.parent
sys.path.insert(0, str(HERE))

from critical_detector import detect_critical_issues
from department_router import load_router, route
from detect import detect_emerging_issues
from evaluate import Evidence, load_truth, score
from pipeline import predict_feedback, run_all_engines
from preprocessing import clean_text, model_text
from recommendations import generate_recommendations, recommend_for_record
from regional_analytics import generate_regional_analytics
from sentiment import add_sentiment_columns, analyze_sentiment
from store_resolver import resolve_store_ids


class TestVoiceOfStoreAI(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.sm = pd.read_csv(ROOT / "data" / "store_master.csv", dtype=str, keep_default_na=False)
        cls.tax = pd.read_csv(ROOT / "data" / "issue_taxonomy.csv")
        cls.cls = pd.read_csv(HERE / "output" / "classified_feedback.csv", dtype={"store_id": str})

    def test_01_all_python_files_compile(self) -> None:
        py_files = [p for p in HERE.glob("*.py")]
        for p in py_files:
            py_compile.compile(str(p), doraise=True)

    def test_02_preprocessing_preserves_hinglish_and_emojis(self) -> None:
        raw = "Agent: namaste! Freezer not working 😡🤢 call +91 9876543210"
        c = clean_text(raw)
        m = model_text(raw)
        self.assertNotIn("9876543210", c)
        self.assertIn("freezer", c)
        self.assertIn("emojifury", m)
        self.assertIn("emojidisgust", m)
        self.assertIn("kwcoldchain", m)

    def test_03_store_resolver_disguised_and_real(self) -> None:
        df = pd.DataFrame(
            [
                {"feedback_id": "F1", "store_id": "", "text": "Curd expired at Kankarbagh branch"},
                {"feedback_id": "F2", "store_id": "ST-NH03L", "text": "Good service"},
                {"feedback_id": "F3", "store_id": "", "text": "App crashing often"},
            ]
        )
        res = resolve_store_ids(df, self.sm)
        self.assertEqual(res.loc[0, "resolved_store_id"], "ST-D69EG")
        self.assertEqual(res.loc[0, "store_resolution_source"], "text_locality")
        self.assertEqual(res.loc[1, "resolved_store_id"], "ST-NH03L")
        self.assertEqual(res.loc[1, "store_resolution_source"], "metadata")
        self.assertTrue(pd.isna(res.loc[2, "resolved_store_id"]))

    def test_04_sentiment_decoupled_from_severity_and_agent_greeting(self) -> None:
        polite_critical = analyze_sentiment(
            "Agent: Thank you calling Saffron Retail, how may I help you? "
            "Customer: Namaste, found a worm in rice packet yesterday, please check.",
            channel="call_centre_ticket",
        )
        angry_minor = analyze_sentiment("Worst parking ever!! 😡🤬", rating=1.0, channel="online_review")
        self.assertEqual(polite_critical["sentiment_label"], "negative")
        self.assertGreater(polite_critical["sentiment_score"], angry_minor["sentiment_score"])
        self.assertEqual(angry_minor["emotional_intensity"], 1.0)

    def test_05_critical_detector_catches_multistore_and_compliance(self) -> None:
        enriched = resolve_store_ids(self.cls, self.sm)
        crit = detect_critical_issues(enriched, store_master=self.sm)
        self.assertGreater(crit["summary"]["compliance_records"], 0)
        ms = {(m["week_start"], m["issue_type_id"]): m for m in crit["multi_store_incidents"]}
        self.assertIn(("2026-08-10", "IT26"), ms)
        it26 = ms[("2026-08-10", "IT26")]
        self.assertGreaterEqual(it26["affected_store_count"], 20)
        self.assertEqual(it26["detection_basis"], "category_spike_and_shared_symptom_text")
        self.assertGreaterEqual(len(it26["matched_symptoms"]), 1)
        self.assertGreater(it26["symptom_match_ratio"], 0.5)

    def test_06_emerging_detector_causal_disguised_and_evidence_valid(self) -> None:
        flags = detect_emerging_issues(self.cls, store_master=self.sm)
        asof = detect_emerging_issues(self.cls, as_of_date="2026-05-06", store_master=self.sm)
        expected_w = flags[flags["as_of_week_start"] == "2026-05-04"].reset_index(drop=True)
        pd.testing.assert_frame_equal(asof.reset_index(drop=True), expected_w)

        # Evaluate against official scorer
        pred = self.cls[["feedback_id", "issue_type_id", "severity", "actionable"]]
        truth = load_truth(ROOT / "data" / "feedback_labels_train.csv")
        inc = pd.read_csv(ROOT / "data" / "emerging_incidents_train.csv", dtype=str)
        ev = Evidence(ROOT / "data" / "feedback.csv", ROOT / "data" / "store_master.csv")
        res = score(pred, truth, flags, inc, ev)
        self.assertEqual(res["n_flags_rejected"], 0)
        self.assertEqual(res["flood_factor"], 1.0)
        self.assertGreaterEqual(res["incidents"][0]["lead_weeks"], 2)

        # Disguised shifted-date (+364d) & renamed store IDs
        cls_dis = self.cls.copy()
        cls_dis["created_at"] = (pd.to_datetime(cls_dis["created_at"]) + pd.Timedelta(days=364)).dt.strftime("%Y-%m-%dT%H:%M:%S")
        cls_dis["store_id"] = cls_dis["store_id"].map(lambda s: f"X-{s}" if pd.notna(s) and str(s) else s)
        sm_dis = self.sm.copy()
        sm_dis["store_id"] = "X-" + sm_dis["store_id"]
        dis_asof = detect_emerging_issues(cls_dis, as_of_date="2027-05-05", store_master=sm_dis)
        self.assertEqual(len(dis_asof), len(expected_w))
        self.assertEqual(
            dis_asof["issue_type_id"].tolist(),
            expected_w["issue_type_id"].tolist(),
        )

    def test_07_regional_and_recommendations_all_5_regions_60_stores(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            bundle = run_all_engines(classified_df=self.cls, week_start="2026-08-10", output_dir=out_dir)
            self.assertEqual(sorted(bundle["regional_analytics"]["regions"].keys()), ["Central", "East", "North", "South", "West"])
            self.assertEqual(len(bundle["regional_analytics"]["stores"]), 60)
            res_spd = bundle["regional_analytics"]["regions"]["West"]["resolution_speed"]
            self.assertTrue(res_spd["is_proxy"])
            self.assertEqual(res_spd["resolution_speed_basis"], "complaint_decay_proxy_to_baseline")
            self.assertIn("post_alert_sentiment_tracking", bundle["sentiment"])
            self.assertEqual(bundle["sentiment"]["post_alert_sentiment_tracking"][0]["tracking_basis"], "post_alert_window")

            # Verify recorded operational fix_events flow end-to-end when supplied
            fix_bundle = run_all_engines(
                classified_df=self.cls,
                week_start="2026-08-10",
                fix_events=[
                    {
                        "store_id": "ST-NWRDO",
                        "issue_type_id": "IT26",
                        "alert_week": "2026-08-10",
                        "fix_week": "2026-08-17",
                        "detected_at": "2026-08-11T09:00:00",
                        "resolved_at": "2026-08-14T15:00:00",
                    }
                ],
            )
            west_fix_spd = fix_bundle["regional_analytics"]["regions"]["West"]["resolution_speed"]
            self.assertFalse(west_fix_spd["is_proxy"])
            self.assertEqual(west_fix_spd["resolution_speed_basis"], "recorded_fix_timestamps")
            self.assertEqual(
                fix_bundle["sentiment"]["post_alert_sentiment_tracking"][0]["tracking_basis"],
                "recorded_operational_fix",
            )
            self.assertEqual(sorted(bundle["recommendations"]["weekly_briefs"].keys()), ["Central", "East", "North", "South", "West"])
            self.assertTrue((out_dir / "ai_intelligence_bundle.json").exists())
            self.assertTrue((out_dir / "weekly_briefs" / "West_2026-08-10.md").exists())
            first_action = bundle["recommendations"]["action_items"][0]
            self.assertIn("owner_tier", first_action)
            self.assertIn("assignee_role", first_action)

        # Check recommendation for non-issue vs actionable
        ni_rec = recommend_for_record("NI01", "Praise", "None", "low", 0, "Great store!")
        self.assertEqual(ni_rec["priority"], "NONE")
        it10_rec = recommend_for_record("IT10", "Refrigeration failure", "Store Ops", "high", 1, "Freezer melted")
        self.assertEqual(it10_rec["priority"], "P0")

    def test_08_handoff_checker_and_score_consistency(self) -> None:
        cmd = [
            sys.executable,
            str(HERE / "check_handoff.py"),
            "--classified", str(HERE / "output" / "classified_feedback.csv"),
            "--flags", str(HERE / "submission" / "R5_emerging_flags.csv"),
            "--taxonomy", str(ROOT / "data" / "issue_taxonomy.csv"),
            "--stores", str(ROOT / "data" / "store_master.csv"),
        ]
        run = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, msg=run.stdout + "\n" + run.stderr)
        self.assertIn("ALL CHECKS PASSED (18/18)", run.stdout)
        score_data = json.loads((HERE / "score.json").read_text(encoding="utf-8"))
        flags_df = pd.read_csv(HERE / "submission" / "R5_emerging_flags.csv")
        self.assertEqual(score_data["n_flags_total"], len(flags_df))

    def test_09_live_predict_feedback_end_to_end(self) -> None:
        out = predict_feedback(
            "The freezer is not working. All frozen products are melting.",
            metadata={"channel": "in_app", "store_id": "ST-KXEU6", "rating": 1.0},
        )
        self.assertEqual(out["classification"]["issue_type_id"], "IT10")
        self.assertEqual(out["classification"]["department"], "Store Ops")
        self.assertIn(out["classification"]["severity"], {"high", "critical"})
        self.assertTrue(out["flags"]["escalate"])
        self.assertEqual(out["recommendation"]["priority"], "P0")
        self.assertEqual(out["recommendation"]["sla_hours"], 4)
        self.assertEqual(out["recommendation"]["owner_tier"], "STORE_MANAGER_AND_REGIONAL_OPS")

    def test_10_cross_channel_dedup_stretch_goal(self) -> None:
        from incident_dedup import deduplicate_cross_channel_incidents

        enriched = resolve_store_ids(self.cls, self.sm)
        res = deduplicate_cross_channel_incidents(enriched, store_master=self.sm, week_start="2026-05-18")
        self.assertGreater(res["summary"]["raw_store_issue_reports"], res["summary"]["deduped_incidents"])
        self.assertGreater(res["summary"]["cross_channel_corroborated"], 0)
        self.assertGreater(res["summary"]["reduction_pct"], 0.0)
        # ST-D69EG IT17 peak week should appear as a single consolidated cross-channel incident
        st_it17 = [i for i in res["incidents"] if i["store_id"] == "ST-D69EG" and i["issue_type_id"] == "IT17"]
        self.assertEqual(len(st_it17), 1)
        self.assertGreaterEqual(st_it17[0]["unique_channel_count"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
