# AI/ML Integration Contract — Member 1 -> Member 2 (Backend) & Member 3 (Frontend)

This document defines the Python interfaces, schemas, model-loading behavior, and error handling exposed by `FULL_CODE_work/pipeline.py` (and its modular engine files).

---

## 1. Environment & Dependencies

Install from `FULL_CODE_work/requirements.txt` (zero `scikit-learn` runtime dependency):

```text
pandas>=2.0.0
numpy>=1.26.0
scipy>=1.11.0
joblib>=1.3.0
```

**Model loading strategy:**
- `pipeline.py` automatically registers its package directory on `sys.path` and uses thread-safe lazy singleton caching (`_load_resources()`).
- Both `from FULL_CODE_work.pipeline import predict_feedback` (from repo root) and `from pipeline import predict_feedback` (with `FULL_CODE_work/` on `sys.path`) work cleanly.

---

## 2. Live Single-Record Interface (Manual Feedback Submission)

```python
from FULL_CODE_work.pipeline import predict_feedback

result = predict_feedback(
    text="The freezer is not working. All frozen products are melting.",
    metadata={
        "channel": "in_app",          # optional: in_app | online_review | call_centre_ticket | staff_shift_note
        "store_id": "ST-KXEU6",       # optional: if omitted/None, inferred from text locality when unambiguous
        "rating": 1.0,                # optional: float 1..5 or None
        "created_at": "2026-08-10T10:00:00"  # optional ISO timestamp
    }
)
```

### Output Schema (`dict`, JSON-serializable)
| Key | Type | Description |
|---|---|---|
| `clean_text` | `str` | Normalized lowercase text |
| `resolved_store_id` | `str \| None` | Store ID from metadata or text locality |
| `store_resolution_source` | `str` | `"metadata"`, `"text_locality"`, or `"unknown"` |
| `store_name` | `str \| None` | Store display name from `store_master.csv` |
| `region` | `str \| None` | `North`, `South`, `East`, `West`, or `Central` |
| `classification.issue_type_id` | `str` | `IT01`–`IT30` or `NI01`–`NI03` |
| `classification.issue_type` | `str` | Official taxonomy label |
| `classification.department` | `str` | Owning function (`Store Ops`, `HR`, `Supply Chain`, `Merchandising`, `Digital`, `None (not actionable)`) |
| `classification.severity` | `str` | `low`, `medium`, `high`, or `critical` (taxonomy floor enforced) |
| `classification.actionable` | `int` | `0` or `1` (`0` forced for `NI01`–`NI03`) |
| `classification.confidence` | `float` | Calibrated score in `[0.0, 1.0]` |
| `sentiment.label` | `str` | `positive`, `neutral`, or `negative` (decoupled from severity) |
| `sentiment.polarity_score` | `float` | `[-1.0, +1.0]` |
| `sentiment.intensity` | `float` | `[0.0, 1.0]` |
| `sentiment.urgency` | `str` | `low`, `medium`, or `high` |
| `flags.safety_flag` | `bool` | `True` for `IT04, IT06, IT08, IT10, IT16, IT17, IT18` |
| `flags.escalate` | `bool` | `True` if safety, `IT27` compliance, or `high`/`critical` |
| `flags.escalation_reason` | `str` | `"safety_policy"`, `"critical_severity"`, `"high_severity"`, `"rbi_payment_compliance"`, or `"none"` |
| `recommendation` | `dict` | `owner_function`, `owner_tier`, `assignee_role`, `priority` (`P0`/`P1`/`P2`/`NONE`), `sla_hours`, `recommended_action`, `evidence` |

---

## 3. Batch Six-Engine Bundle (`run_all_engines`)

```python
from FULL_CODE_work.pipeline import run_all_engines

bundle = run_all_engines(
    feedback_df=feedback_df,     # OR classified_df=classified_df
    week_start="2026-08-10",     # optional YYYY-MM-DD (defaults to latest week)
    output_dir="FULL_CODE_work/output",
    fix_events=None              # optional list[dict]: [{"store_id": "ST-D69EG", "issue_type_id": "IT17", "fix_week": "2026-05-18", "alert_week": "2026-05-04", "detected_at": "2026-05-06", "resolved_at": "2026-05-19"}]
)
```

### Returned `bundle` Keys (JSON-serializable)
1. `executive_kpis`: total records, resolved store count, actionable count, critical count, escalated count, emerging flags, multi-store incidents, avg sentiment.
2. `critical`: `{summary, multi_store_incidents, top_record_escalations}` — multi-store incidents verify both category spike AND shared symptom terms across stores (`matched_symptoms`, `symptom_match_store_count`, `symptom_match_ratio`, `detection_basis: "category_spike_and_shared_symptom_text"`).
3. `emerging_flags`: causal weekly flags matching `R5_emerging_flags.csv` schema (`as_of_week_start`, `store_id`, `issue_type_id`, `confidence`, `evidence_feedback_ids`).
4. `sentiment`: `{overall, by_channel, by_region, weekly_trend, post_alert_sentiment_tracking}` — tracks post-alert sentiment windows by default (`tracking_basis: "post_alert_window"`), or switches to `tracking_basis: "recorded_operational_fix"` when `fix_events` are passed to `run_all_engines()` / `--fix-events`.
5. `regional_analytics`: `{regions: {Central, East, North, South, West}, stores: [60 store objects]}` — includes `resolution_speed`: when `fix_events` are omitted, reports `is_proxy: True`, `resolution_speed_basis: "complaint_decay_proxy_to_baseline"` (weekly complaint decay back to baseline); when `fix_events` with resolution timestamps are passed, reports `is_proxy: False`, `resolution_speed_basis: "recorded_fix_timestamps"`. Also includes `top_5_issues` with `trend_arrow` & `evidence_quotes`, `health_score`, and `issue_density_per_1k_footfall`.
6. `recommendations`: `{escalation_rules, action_items, weekly_briefs}` — every action item includes `owner_function`, `owner_tier` (`HQ_FUNCTION_LEAD` / `REGIONAL_FUNCTION_LEAD` / `STORE_MANAGER_AND_REGIONAL_OPS` / `STORE_MANAGER`), `assignee_role`, `priority`, `sla_hours`, and `recommended_action`.
7. `deduped_incidents`: `{summary: {raw_store_issue_reports, deduped_incidents, cross_channel_corroborated, reduction_pct}, incidents: [...]}` — consolidates duplicate reports of the same `(store_id, issue_type_id, week_start)` across `online_review`, `in_app`, `staff_shift_note`, and `call_centre_ticket`.

---

## 4. Canonical Submission & Handoff Paths (Inside `FULL_CODE_work/`)
- `FULL_CODE_work/submission/R5_predictions.csv`
- `FULL_CODE_work/submission/R5_emerging_flags.csv` (40 rows, max 2/week)
- `FULL_CODE_work/submission/detector_cmd.txt`
- `FULL_CODE_work/output/classified_feedback.csv`
- `FULL_CODE_work/score.json` (official `evaluate.py` score on the canonical submission files)
- `FULL_CODE_work/handoff_member2.zip` (built via `make_handoff_zip.py` after `check_handoff.py` passes 18/18)
