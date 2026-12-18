"""Stretch Goal: Cross-Channel Incident De-duplication.

Consolidates identical (store, issue_type, week) operational incidents reported
across multiple channels (online_review, in_app, staff_shift_note,
call_centre_ticket) into a single de-duplicated incident record.
"""

from __future__ import annotations

import pandas as pd

NON_ISSUE = {"NI01", "NI02", "NI03"}
SEV_RANK = {"critical": 3, "high": 2, "medium": 1, "low": 0}


def deduplicate_cross_channel_incidents(
    enriched_df: pd.DataFrame,
    store_master: pd.DataFrame | None = None,
    week_start: str | None = None,
) -> dict:
    """De-duplicate same-store, same-issue, same-week reports across channels."""
    work = enriched_df.copy()
    work["created_dt"] = pd.to_datetime(work["created_at"], errors="coerce")
    work = work.dropna(subset=["created_dt"]).copy()
    work["week_start"] = work["created_dt"].dt.to_period("W-SUN").dt.start_time.dt.strftime("%Y-%m-%d")

    if week_start is not None:
        work = work[work["week_start"] == week_start].copy()

    store_col = "resolved_store_id" if "resolved_store_id" in work.columns else "store_id"
    has_store = work[store_col].notna() & (work[store_col].astype(str).str.strip() != "")
    work = work[has_store & (~work["issue_type_id"].isin(NON_ISSUE))].copy()

    if work.empty:
        return {
            "summary": {
                "raw_store_issue_reports": 0,
                "deduped_incidents": 0,
                "cross_channel_corroborated": 0,
                "reduction_pct": 0.0,
            },
            "incidents": [],
        }

    work["store_key"] = work[store_col].astype(str).str.strip().str.upper()
    work["sev_rank"] = work["severity"].astype(str).str.lower().map(SEV_RANK).fillna(0)
    work["channel_str"] = work.get("channel", pd.Series("unknown", index=work.index)).fillna("unknown").astype(str)

    name_map, reg_map = {}, {}
    if store_master is not None and not store_master.empty:
        name_map = dict(zip(store_master["store_id"].str.upper(), store_master["store_name"]))
        reg_map = dict(zip(store_master["store_id"].str.upper(), store_master["region"]))

    incidents = []
    corroborated = 0
    for (wk, sid, iid), g in work.groupby(["week_start", "store_key", "issue_type_id"]):
        g_sorted = g.sort_values(["sev_rank", "confidence", "created_dt"], ascending=[False, False, True])
        channels = sorted(g_sorted["channel_str"].unique().tolist())
        is_cross = len(channels) >= 2
        if is_cross:
            corroborated += 1
        span_hours = round(float((g_sorted["created_dt"].max() - g_sorted["created_dt"].min()).total_seconds() / 3600.0), 1)
        incidents.append(
            {
                "week_start": str(wk),
                "store_id": str(sid),
                "store_name": name_map.get(str(sid), str(sid)),
                "region": reg_map.get(str(sid), "Unknown"),
                "issue_type_id": str(iid),
                "issue_type": str(g_sorted["issue_type"].iloc[0]) if "issue_type" in g_sorted.columns else str(iid),
                "department": str(g_sorted["department"].iloc[0]) if "department" in g_sorted.columns else "Store Ops",
                "max_severity": str(g_sorted["severity"].iloc[0]),
                "raw_report_count": int(len(g_sorted)),
                "unique_channel_count": int(len(channels)),
                "channels_reported": channels,
                "cross_channel_corroborated": is_cross,
                "time_span_hours": span_hours,
                "evidence_feedback_ids": g_sorted["feedback_id"].astype(str).tolist(),
                "representative_quotes": g_sorted["text"].astype(str).head(3).tolist(),
            }
        )

    incidents.sort(
        key=lambda x: (
            not x["cross_channel_corroborated"],
            -SEV_RANK.get(x["max_severity"], 0),
            -x["raw_report_count"],
        )
    )
    raw_cnt = len(work)
    dedup_cnt = len(incidents)
    red_pct = round((1.0 - dedup_cnt / raw_cnt) * 100.0, 2) if raw_cnt else 0.0

    return {
        "summary": {
            "raw_store_issue_reports": raw_cnt,
            "deduped_incidents": dedup_cnt,
            "cross_channel_corroborated": corroborated,
            "reduction_pct": red_pct,
        },
        "incidents": incidents,
    }
