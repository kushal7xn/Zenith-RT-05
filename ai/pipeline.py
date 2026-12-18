"""Unified AI/ML Integration Facade for Member 2 (Backend) & Member 3 (Frontend).

Exposes all six Voice-of-Store AI engines behind clean, stateless-looking
Python functions with lazy singleton caching for models and reference tables.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
from pathlib import Path

import joblib
import pandas as pd

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from critical_detector import classify_escalation_reason, detect_critical_issues
from department_router import load_router
from detect import detect_emerging_issues
from incident_dedup import deduplicate_cross_channel_incidents
from predict import classify_dataframe, load_calibration
from preprocessing import clean_text
from recommendations import ESCALATION_RULES, generate_recommendations, recommend_for_record
from regional_analytics import generate_regional_analytics
from sentiment import add_sentiment_columns, analyze_sentiment, summarize_sentiment
from store_resolver import extract_localities, resolve_store_from_text, resolve_store_ids

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA_DIR = HERE / "data" if (HERE / "data").is_dir() else ROOT / "data"
MODEL_DIR = HERE / "models"
OUTPUT_DIR = HERE / "output"

_LOCK = threading.Lock()
_CACHE: dict = {}


def _load_resources(data_dir: Path = DATA_DIR, model_dir: Path = MODEL_DIR, load_models: bool = True) -> dict:
    """Lazy-load taxonomy, store_master, locality rules, and optionally joblib models."""
    with _LOCK:
        if "taxonomy" not in _CACHE:
            tax_path = data_dir / "issue_taxonomy.csv"
            sm_path = data_dir / "store_master.csv"
            _CACHE["taxonomy"] = pd.read_csv(tax_path)
            _CACHE["router"] = load_router(tax_path)
            sm = pd.read_csv(sm_path, dtype=str, keep_default_na=False)
            _CACHE["store_master"] = sm
            _CACHE["locality_rules"] = extract_localities(sm)
            _CACHE["store_meta"] = {
                r.store_id.upper(): {
                    "store_name": r.store_name,
                    "region": r.region,
                    "format": r.format,
                    "city": r.city,
                }
                for r in sm.itertuples(index=False)
            }
        if load_models and "issue_model" not in _CACHE:
            _CACHE["issue_model"] = joblib.load(model_dir / "issue.joblib")
            _CACHE["severity_model"] = joblib.load(model_dir / "severity.joblib")
            _CACHE["actionable_model"] = joblib.load(model_dir / "actionable.joblib")
            _CACHE["calibration"] = load_calibration(model_dir)
        return _CACHE


def predict_feedback(text: str, metadata: dict | None = None) -> dict:
    """Classify and enrich a single feedback submission (live Section 10 interface).

    Args:
        text: Raw customer review, staff note, or transcript.
        metadata: Optional dict with keys 'channel', 'store_id', 'rating', 'created_at'.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("feedback text must be a non-empty string")

    meta = metadata or {}
    res = _load_resources(load_models=True)

    raw_store = meta.get("store_id")
    raw_store_clean = str(raw_store).strip().upper() if raw_store and str(raw_store).strip() else ""
    if raw_store_clean:
        resolved_store = raw_store_clean
        store_source = "metadata"
    else:
        inferred = resolve_store_from_text(text, res["locality_rules"])
        resolved_store = inferred
        store_source = "text_locality" if inferred else "unknown"

    row_df = pd.DataFrame(
        [
            {
                "feedback_id": str(meta.get("feedback_id") or "LIVE-SINGLE"),
                "channel": str(meta.get("channel") or "in_app"),
                "created_at": str(meta.get("created_at") or pd.Timestamp.now("UTC").isoformat()),
                "store_id": raw_store_clean or None,
                "rating": meta.get("rating"),
                "text": text,
            }
        ]
    )

    classified = classify_dataframe(
        row_df,
        res["issue_model"],
        res["severity_model"],
        res["actionable_model"],
        res["taxonomy"],
        res["router"],
        res["calibration"],
    )
    rec = classified.iloc[0]
    sent = analyze_sentiment(text, rating=meta.get("rating"), channel=meta.get("channel"))
    is_crit, crit_reason = classify_escalation_reason(rec)
    recommendation = recommend_for_record(
        issue_type_id=str(rec["issue_type_id"]),
        issue_type=str(rec["issue_type"]),
        owner_function=str(rec["department"]),
        severity=str(rec["severity"]),
        actionable=int(rec["actionable"]),
        evidence_text=text,
    )

    store_info = res["store_meta"].get(resolved_store, {}) if resolved_store else {}
    return {
        "clean_text": clean_text(text),
        "resolved_store_id": resolved_store,
        "store_resolution_source": store_source,
        "store_name": store_info.get("store_name"),
        "region": store_info.get("region"),
        "classification": {
            "issue_type_id": str(rec["issue_type_id"]),
            "issue_type": str(rec["issue_type"]),
            "department": str(rec["department"]),
            "severity": str(rec["severity"]),
            "actionable": int(rec["actionable"]),
            "confidence": float(rec["confidence"]),
        },
        "sentiment": {
            "label": sent["sentiment_label"],
            "polarity_score": sent["sentiment_score"],
            "intensity": sent["emotional_intensity"],
            "urgency": sent["urgency_level"],
        },
        "flags": {
            "safety_flag": bool(rec["safety_flag"]),
            "escalate": bool(rec["escalate"] or is_crit),
            "escalation_reason": crit_reason,
        },
        "recommendation": recommendation,
    }


def run_feedback_intelligence(
    feedback_df: pd.DataFrame,
    store_master: pd.DataFrame | None = None,
    taxonomy: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Run Engine 1 classification + store locality resolution + Engine 4 sentiment."""
    res = _load_resources(load_models=True)
    sm = store_master if store_master is not None else res["store_master"]
    tax = taxonomy if taxonomy is not None else res["taxonomy"]
    classified = classify_dataframe(
        feedback_df,
        res["issue_model"],
        res["severity_model"],
        res["actionable_model"],
        tax,
        res["router"],
        res["calibration"],
    )
    enriched = resolve_store_ids(classified, sm)
    return add_sentiment_columns(enriched)


def run_all_engines(
    feedback_df: pd.DataFrame | None = None,
    classified_df: pd.DataFrame | None = None,
    week_start: str | None = None,
    output_dir: str | Path | None = None,
    fix_events: list[dict] | None = None,
) -> dict:
    """Execute all 6 engines from raw feedback or pre-classified feedback CSV."""
    need_models = classified_df is None
    res = _load_resources(load_models=need_models)
    sm = res["store_master"]
    tax = res["taxonomy"]

    if classified_df is not None:
        enriched = resolve_store_ids(classified_df.copy(), sm)
        if "sentiment_score" not in enriched.columns:
            enriched = add_sentiment_columns(enriched)
    elif feedback_df is not None:
        enriched = run_feedback_intelligence(feedback_df, store_master=sm, taxonomy=tax)
    else:
        raise ValueError("Provide either feedback_df or classified_df")

    emerging_flags = detect_emerging_issues(enriched, store_master=sm)
    critical = detect_critical_issues(enriched, store_master=sm, as_of_week=week_start)
    sentiment_summary = summarize_sentiment(
        enriched, store_master=sm, emerging_flags=emerging_flags, fix_events=fix_events
    )
    regional = generate_regional_analytics(
        enriched, emerging_flags, critical, sm, week_start=week_start, fix_events=fix_events
    )
    recommendations = generate_recommendations(
        enriched, critical, emerging_flags, regional, tax, week_start=regional.get("week_start")
    )
    deduped = deduplicate_cross_channel_incidents(
        enriched, store_master=sm, week_start=regional.get("week_start")
    )

    bundle = {
        "week_start": regional.get("week_start"),
        "available_weeks": regional.get("available_weeks", []),
        "executive_kpis": {
            "total_records": int(len(enriched)),
            "resolved_store_records": int(enriched["resolved_store_id"].notna().sum()),
            "actionable_records": int((enriched["actionable"] == 1).sum()),
            "critical_records": critical["summary"]["critical_records"],
            "escalated_records": int(enriched["escalate"].sum()),
            "emerging_flags_total": int(len(emerging_flags)),
            "multi_store_incidents_total": critical["summary"]["multi_store_incident_count"],
            "deduped_week_incidents": deduped["summary"]["deduped_incidents"],
            "cross_channel_corroborated_incidents": deduped["summary"]["cross_channel_corroborated"],
            "avg_sentiment": sentiment_summary["overall"]["avg_sentiment"],
        },
        "critical": {
            "summary": critical["summary"],
            "multi_store_incidents": critical["multi_store_incidents"],
            "top_record_escalations": critical["record_escalations"][:100],
        },
        "deduped_incidents": deduped,
        "emerging_flags": emerging_flags.to_dict(orient="records"),
        "sentiment": sentiment_summary,
        "regional_analytics": {
            "regions": regional["regions"],
            "stores": regional["stores"],
        },
        "recommendations": {
            "escalation_rules": ESCALATION_RULES,
            "action_items": recommendations["action_items"],
            "weekly_briefs": recommendations["weekly_briefs"],
        },
    }

    if output_dir is not None:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        briefs_dir = out / "weekly_briefs"
        briefs_dir.mkdir(parents=True, exist_ok=True)

        sub_dir = HERE / "submission"
        sub_dir.mkdir(parents=True, exist_ok=True)
        emerging_flags.to_csv(sub_dir / "R5_emerging_flags.csv", index=False)
        (out / "ai_intelligence_bundle.json").write_text(
            json.dumps(bundle, indent=2, default=str), encoding="utf-8"
        )
        wk = regional.get("week_start") or "latest"
        for region, b in recommendations["weekly_briefs"].items():
            (briefs_dir / f"{region}_{wk}.md").write_text(b["markdown_brief"], encoding="utf-8")

    return bundle


def _load_fix_events(path: str | None) -> list[dict] | None:
    if not path:
        return None
    p = Path(path)
    if p.suffix.lower() == ".json":
        return json.loads(p.read_text(encoding="utf-8"))
    return pd.read_csv(p).to_dict(orient="records")


def main() -> None:
    ap = argparse.ArgumentParser(description="Run integrated 6-engine Voice-of-Store AI pipeline")
    ap.add_argument("--classified", default=None, help="Optional pre-classified CSV (skips sklearn inference)")
    ap.add_argument("--feedback", default=str(DATA_DIR / "feedback.csv"), help="Raw feedback.csv")
    ap.add_argument("--week", default=None, help="Target week_start YYYY-MM-DD (default: latest)")
    ap.add_argument("--fix-events", default=None, help="Optional JSON/CSV of recorded operational fix events")
    ap.add_argument("--out-dir", default=str(OUTPUT_DIR), help="Directory for structured outputs")
    args = ap.parse_args()

    fix_events = _load_fix_events(args.fix_events)
    if args.classified:
        cls_df = pd.read_csv(args.classified, dtype={"store_id": str})
        bundle = run_all_engines(classified_df=cls_df, week_start=args.week, output_dir=args.out_dir, fix_events=fix_events)
    else:
        fb_df = pd.read_csv(args.feedback, dtype={"store_id": str})
        bundle = run_all_engines(feedback_df=fb_df, week_start=args.week, output_dir=args.out_dir, fix_events=fix_events)

    print("Pipeline complete for week:", bundle["week_start"])
    print("Executive KPIs:", json.dumps(bundle["executive_kpis"], indent=2))


if __name__ == "__main__":
    main()
