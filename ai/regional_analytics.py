"""Engine 5: Regional & Store-Level Operational Analytics.

Aggregates classified, sentiment-enriched feedback across all 60 stores and
5 regions (North, South, East, West, Central) with footfall-normalized issue
density, store health scores, week-over-week trend arrows, and top-5 issues.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

NON_ISSUE = {"NI01", "NI02", "NI03"}
SEV_RANK = {"critical": 3, "high": 2, "medium": 1, "low": 0}


def _trend_arrow(cur: int, prev: int) -> str:
    if prev == 0:
        return "↑" if cur >= 2 else "→"
    ratio = (cur - prev) / prev
    if ratio >= 0.15 and (cur - prev) >= 2:
        return "↑"
    if ratio <= -0.15 and (prev - cur) >= 2:
        return "↓"
    return "→"


def _compute_health_score(
    actionable_count: int,
    critical_or_high: int,
    total_count: int,
    avg_sentiment: float,
) -> float:
    """Transparent 0-100 store/region health score."""
    if total_count == 0:
        return 100.0
    actionable_rate = actionable_count / total_count
    crit_rate = critical_or_high / total_count
    sent_penalty = max(0.0, -avg_sentiment) * 20.0
    score = 100.0 - (actionable_rate * 25.0) - (crit_rate * 90.0) - sent_penalty
    return round(float(np.clip(score, 0.0, 100.0)), 1)


def _compute_regional_resolution_speed(
    region_all_df: pd.DataFrame,
    weeks_upto_target: list[str],
    region_stores: set[str] | None = None,
    fix_events: list[dict] | None = None,
) -> dict:
    """Measure regional resolution speed from fix_events if provided, else complaint-decay proxy.

    When fix_events are absent, computes a transparent complaint-decay proxy: for every
    elevated store-issue spike (count >= 3 and >= 2x prior 4-week mean), tracks how
    many weeks (1..4) it takes for weekly complaints to subside to <= max(1, prior_mean).
    """
    if fix_events is not None and region_stores is not None:
        reg_fixes = [e for e in fix_events if str(e.get("store_id", "")).upper() in region_stores]
        durations_wks = []
        durations_days = []
        for e in reg_fixes:
            if e.get("resolved_at") and e.get("detected_at"):
                dt_days = (pd.Timestamp(e["resolved_at"]) - pd.Timestamp(e["detected_at"])).total_seconds() / 86400.0
                if dt_days >= 0:
                    durations_days.append(dt_days)
                    durations_wks.append(dt_days / 7.0)
            elif e.get("fix_week") and e.get("alert_week"):
                wk_diff = (pd.Timestamp(e["fix_week"]) - pd.Timestamp(e["alert_week"])).days / 7.0
                if wk_diff >= 0:
                    durations_wks.append(wk_diff)
        return {
            "is_proxy": False,
            "resolution_speed_basis": "recorded_fix_timestamps",
            "evaluated_episodes": len(reg_fixes),
            "resolved_episodes": len(durations_wks),
            "avg_resolution_weeks": round(float(np.mean(durations_wks)), 2) if durations_wks else None,
            "avg_resolution_days": round(float(np.mean(durations_days)), 2) if durations_days else None,
            "pct_resolved_within_2_weeks": round(sum(1 for d in durations_wks if d <= 2.0) / len(reg_fixes), 3) if reg_fixes else None,
        }

    issues = region_all_df[
        (~region_all_df["issue_type_id"].isin(NON_ISSUE))
        & (region_all_df["store_key"] != "")
        & (region_all_df["week_start"].isin(weeks_upto_target))
    ]
    if issues.empty or len(weeks_upto_target) < 3:
        return {
            "is_proxy": True,
            "resolution_speed_basis": "complaint_decay_proxy_to_baseline",
            "evaluated_episodes": 0,
            "resolved_episodes": 0,
            "avg_resolution_weeks": None,
            "pct_resolved_within_2_weeks": None,
        }

    tbl = (
        issues.groupby(["store_key", "issue_type_id", "week_start"])
        .size()
        .unstack(fill_value=0)
        .reindex(columns=weeks_upto_target, fill_value=0)
    )
    n_w = len(weeks_upto_target)
    durations = []
    evaluated = 0
    for idx in range(1, n_w - 1):
        lo = max(0, idx - 4)
        prior = tbl.iloc[:, lo:idx].mean(axis=1)
        cur = tbl.iloc[:, idx]
        spiking = (cur >= 3) & (cur >= 2.0 * prior.clip(lower=0.5))
        for key in tbl.index[spiking]:
            if idx > 1 and tbl.loc[key].iloc[idx - 1] >= 3 and tbl.loc[key].iloc[idx - 1] >= 2.0 * prior.loc[key]:
                continue
            evaluated += 1
            baseline_ceil = max(1.0, float(prior.loc[key]))
            for step in range(1, min(5, n_w - idx)):
                if float(tbl.loc[key].iloc[idx + step]) <= baseline_ceil:
                    durations.append(step)
                    break

    resolved = len(durations)
    return {
        "is_proxy": True,
        "resolution_speed_basis": "complaint_decay_proxy_to_baseline",
        "evaluated_episodes": evaluated,
        "resolved_episodes": resolved,
        "avg_resolution_weeks": round(float(np.mean(durations)), 2) if durations else None,
        "pct_resolved_within_2_weeks": round(sum(1 for d in durations if d <= 2) / evaluated, 3) if evaluated else None,
    }


def generate_regional_analytics(
    enriched_df: pd.DataFrame,
    emerging_flags: pd.DataFrame | None,
    critical_dict: dict | None,
    store_master: pd.DataFrame,
    week_start: str | None = None,
    fix_events: list[dict] | None = None,
) -> dict:
    """Generate structured regional and 60-store analytics for a target week."""
    work = enriched_df.copy()
    work["created_dt"] = pd.to_datetime(work["created_at"], errors="coerce")
    work = work.dropna(subset=["created_dt"]).copy()
    work["week_start"] = work["created_dt"].dt.to_period("W-SUN").dt.start_time.dt.strftime("%Y-%m-%d")

    weeks_sorted = sorted(work["week_start"].unique())
    if not weeks_sorted:
        return {"week_start": week_start, "regions": {}, "stores": []}

    target_week = week_start if (week_start and week_start in weeks_sorted) else weeks_sorted[-1]
    t_idx = weeks_sorted.index(target_week)
    prev_week = weeks_sorted[t_idx - 1] if t_idx > 0 else None

    store_col = "resolved_store_id" if "resolved_store_id" in work.columns else "store_id"
    work["store_key"] = work[store_col].fillna("").astype(str).str.strip().str.upper()

    sm = store_master.copy()
    sm["store_id"] = sm["store_id"].astype(str).str.strip().str.upper()
    sm["avg_weekly_footfall"] = pd.to_numeric(sm.get("avg_weekly_footfall", 10000), errors="coerce").fillna(10000.0)
    reg_map = dict(zip(sm["store_id"], sm["region"]))
    name_map = dict(zip(sm["store_id"], sm["store_name"]))
    work["region_key"] = work["store_key"].map(reg_map).fillna("Unknown")

    cur_df = work[work["week_start"] == target_week].copy()
    prev_df = work[work["week_start"] == prev_week].copy() if prev_week else work.iloc[0:0].copy()

    flg = emerging_flags.copy() if (emerging_flags is not None and not emerging_flags.empty) else pd.DataFrame(
        columns=["as_of_week_start", "store_id", "issue_type_id", "confidence", "evidence_feedback_ids"]
    )
    if not flg.empty:
        flg["store_id"] = flg["store_id"].astype(str).str.upper()
        flg["region_key"] = flg["store_id"].map(reg_map).fillna("Unknown")

    multi_inc = (critical_dict or {}).get("multi_store_incidents", [])
    cur_multi = [m for m in multi_inc if m.get("week_start") == target_week]

    # ---- Regional summaries (all 5 regions in store_master)
    regions_out = {}
    for region in sorted(sm["region"].dropna().unique()):
        reg_stores = sm[sm["region"] == region]
        reg_footfall = float(reg_stores["avg_weekly_footfall"].sum())
        rcur = cur_df[cur_df["region_key"] == region]
        rprev = prev_df[prev_df["region_key"] == region]

        r_issues = rcur[~rcur["issue_type_id"].isin(NON_ISSUE)].copy()
        rprev_issues = rprev[~rprev["issue_type_id"].isin(NON_ISSUE)].copy()

        actionable_cnt = int((rcur["actionable"] == 1).sum()) if len(rcur) else 0
        crit_cnt = int((rcur["severity"] == "critical").sum()) if len(rcur) else 0
        high_crit_cnt = int(rcur["severity"].isin(["high", "critical"]).sum()) if len(rcur) else 0
        avg_sent = round(float(rcur["sentiment_score"].mean()), 4) if ("sentiment_score" in rcur.columns and len(rcur)) else 0.0
        prev_sent = round(float(rprev["sentiment_score"].mean()), 4) if ("sentiment_score" in rprev.columns and len(rprev)) else None
        sent_delta = round(avg_sent - prev_sent, 4) if prev_sent is not None else None

        # Top 5 issues for the region
        top5 = []
        if not r_issues.empty:
            prev_counts = rprev_issues["issue_type_id"].value_counts().to_dict()
            for issue_id, cnt in r_issues["issue_type_id"].value_counts().head(5).items():
                ig = r_issues[r_issues["issue_type_id"] == issue_id].copy()
                ig["sev_rank"] = ig["severity"].astype(str).str.lower().map(SEV_RANK).fillna(0)
                ig = ig.sort_values(["sev_rank", "confidence"], ascending=[False, False])

                store_breakdown = [
                    {
                        "store_id": str(sid),
                        "store_name": name_map.get(str(sid), str(sid)),
                        "count": int(scnt),
                    }
                    for sid, scnt in ig["store_key"].value_counts().head(5).items()
                ]
                quotes = [
                    {
                        "feedback_id": str(row.feedback_id),
                        "store_id": str(row.store_key),
                        "severity": str(row.severity),
                        "text": str(row.text)[:240],
                    }
                    for row in ig.head(3).itertuples(index=False)
                ]
                prev_cnt = int(prev_counts.get(issue_id, 0))
                top5.append(
                    {
                        "issue_type_id": str(issue_id),
                        "issue_type": str(ig["issue_type"].iloc[0]) if "issue_type" in ig.columns else str(issue_id),
                        "owner_function": str(ig["department"].iloc[0]) if "department" in ig.columns else "Store Ops",
                        "count": int(cnt),
                        "prev_week_count": prev_cnt,
                        "delta": int(cnt) - prev_cnt,
                        "trend_arrow": _trend_arrow(int(cnt), prev_cnt),
                        "max_severity": str(ig["severity"].iloc[0]),
                        "high_or_critical_count": int(ig["severity"].isin(["high", "critical"]).sum()),
                        "affected_store_count": int(ig["store_key"].nunique()),
                        "affected_stores": store_breakdown,
                        "evidence_quotes": quotes,
                    }
                )

        reg_emerging = []
        if not flg.empty:
            ef = flg[(flg["region_key"] == region) & (flg["as_of_week_start"] == target_week)]
            for r in ef.itertuples(index=False):
                reg_emerging.append(
                    {
                        "store_id": str(r.store_id),
                        "store_name": name_map.get(str(r.store_id), str(r.store_id)),
                        "issue_type_id": str(r.issue_type_id),
                        "confidence": float(r.confidence),
                        "evidence_feedback_ids": str(r.evidence_feedback_ids).split(";"),
                    }
                )

        reg_multi = [m for m in cur_multi if region in m.get("affected_regions", [])]

        # Resolution/recovery speed across elevated store-issue episodes in region
        reg_all_flg = flg[flg["region_key"] == region] if not flg.empty else flg
        reg_hist = work[work["region_key"] == region]
        reg_store_set = set(reg_stores["store_id"].tolist())
        res_speed = _compute_regional_resolution_speed(
            reg_hist,
            weeks_sorted[: t_idx + 1],
            region_stores=reg_store_set,
            fix_events=fix_events,
        )
        density = round((len(r_issues) / reg_footfall) * 1000.0, 4) if reg_footfall > 0 else 0.0

        regions_out[region] = {
            "region": region,
            "week_start": target_week,
            "prev_week_start": prev_week,
            "store_count": int(len(reg_stores)),
            "total_feedback": int(len(rcur)),
            "issue_count": int(len(r_issues)),
            "actionable_count": actionable_cnt,
            "critical_count": crit_cnt,
            "high_or_critical_count": high_crit_cnt,
            "issue_density_per_1k_footfall": density,
            "avg_sentiment": avg_sent,
            "sentiment_delta_wow": sent_delta,
            "health_score": _compute_health_score(actionable_cnt, high_crit_cnt, len(rcur), avg_sent),
            "resolution_speed": res_speed,
            "top_5_issues": top5,
            "emerging_incidents": reg_emerging,
            "multi_store_incidents": reg_multi,
            "historical_emerging_flags_count": int(len(reg_all_flg)),
        }

    # ---- Per-store summaries (all 60 stores)
    stores_out = []
    for srow in sm.itertuples(index=False):
        sid = srow.store_id
        scur = cur_df[cur_df["store_key"] == sid]
        sall = work[work["store_key"] == sid]
        s_issues = scur[~scur["issue_type_id"].isin(NON_ISSUE)]
        act_cnt = int((scur["actionable"] == 1).sum()) if len(scur) else 0
        hc_cnt = int(scur["severity"].isin(["high", "critical"]).sum()) if len(scur) else 0
        crit_cnt = int((scur["severity"] == "critical").sum()) if len(scur) else 0
        avg_sent = round(float(scur["sentiment_score"].mean()), 4) if ("sentiment_score" in scur.columns and len(scur)) else 0.0
        cum_sent = round(float(sall["sentiment_score"].mean()), 4) if ("sentiment_score" in sall.columns and len(sall)) else 0.0
        footfall = float(srow.avg_weekly_footfall)
        top_issue = str(s_issues["issue_type_id"].value_counts().index[0]) if not s_issues.empty else None
        s_flags = int((flg["store_id"] == sid).sum()) if not flg.empty else 0

        stores_out.append(
            {
                "store_id": sid,
                "store_name": str(srow.store_name),
                "city": str(srow.city),
                "state": str(srow.state),
                "region": str(srow.region),
                "format": str(srow.format),
                "avg_weekly_footfall": int(footfall),
                "week_feedback_count": int(len(scur)),
                "week_issue_count": int(len(s_issues)),
                "week_actionable_count": act_cnt,
                "week_critical_count": crit_cnt,
                "week_issue_density_per_1k_footfall": round((len(s_issues) / footfall) * 1000.0, 4) if footfall > 0 else 0.0,
                "week_avg_sentiment": avg_sent,
                "cumulative_feedback_count": int(len(sall)),
                "cumulative_avg_sentiment": cum_sent,
                "health_score": _compute_health_score(act_cnt, hc_cnt, len(scur), avg_sent),
                "top_issue_id": top_issue,
                "total_emerging_flags": s_flags,
            }
        )

    stores_out.sort(key=lambda x: (x["health_score"], -x["week_issue_count"]))
    return {
        "week_start": target_week,
        "prev_week_start": prev_week,
        "available_weeks": weeks_sorted,
        "regions": regions_out,
        "stores": stores_out,
    }
