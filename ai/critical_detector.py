"""Engine 2: Critical Issue Detection (Individual Escalations + Multi-Store Clusters).

Identifies:
  1. Individual high-priority safety, payment/compliance (IT27), food quality,
     and critical operational records.
  2. Synchronized multi-store incidents where multiple stores report matching
     symptoms in the same week (e.g., chain-wide app outages or payment failures).
"""

from __future__ import annotations

from collections import Counter
import re

import numpy as np
import pandas as pd

from department_router import COMPLIANCE_ISSUES, SAFETY_ISSUES

STOPWORDS = {
    "the", "and", "for", "was", "not", "this", "that", "with", "from", "have", "had",
    "has", "are", "but", "you", "your", "they", "their", "our", "very", "too", "all",
    "store", "saffron", "market", "hyper", "express", "branch", "customer", "agent",
    "please", "pls", "fyi", "shift", "today", "yesterday", "yday", "again", "still",
    "hai", "mein", "nahi", "kar", "kiya", "kya", "tha", "thi", "the", "aur", "par",
    "illa", "illai", "romba", "enna", "aahe", "madhe", "zala", "naahi", "la", "ku",
}
SYMPTOM_TOK_RE = re.compile(r"[a-z]{3,}")

CRITICAL_DOMAINS = {
    "IT04": "staff_misconduct",
    "IT06": "hygiene_pest",
    "IT08": "physical_safety",
    "IT09": "facility_leak",
    "IT10": "food_safety_cold_chain",
    "IT11": "equipment_failure",
    "IT16": "food_safety_expiry",
    "IT17": "food_safety_contamination",
    "IT18": "allergen_compliance",
    "IT26": "digital_outage",
    "IT27": "payment_rbi_compliance",
}

NON_ISSUE = {"NI01", "NI02", "NI03"}


def classify_escalation_reason(row) -> tuple[bool, str]:
    """Determine whether a single record is critical/escalated and why."""
    issue_id = str(getattr(row, "issue_type_id", "")).upper()
    sev = str(getattr(row, "severity", "low")).lower()
    if issue_id in NON_ISSUE:
        return False, "none"
    if sev == "critical":
        return True, "critical_severity"
    if issue_id in SAFETY_ISSUES:
        return True, "safety_policy"
    if issue_id in COMPLIANCE_ISSUES:
        return True, "rbi_payment_compliance"
    if sev == "high":
        return True, "high_severity"
    return False, "none"


def detect_critical_issues(
    enriched_df: pd.DataFrame,
    store_master: pd.DataFrame | None = None,
    as_of_week: str | None = None,
    lookback_weeks: int = 8,
    min_stores: int = 3,
) -> dict:
    """Detect both individual critical escalations and multi-store critical clusters."""
    work = enriched_df.copy()
    work["created_dt"] = pd.to_datetime(work["created_at"], errors="coerce")
    work = work.dropna(subset=["created_dt"]).copy()
    work["week_start"] = work["created_dt"].dt.to_period("W-SUN").dt.start_time.dt.strftime("%Y-%m-%d")

    if as_of_week is not None:
        cutoff_mon = pd.Timestamp(as_of_week).normalize()
        cutoff_mon = cutoff_mon - pd.Timedelta(days=cutoff_mon.weekday())
        work = work[work["week_start"] <= cutoff_mon.date().isoformat()].copy()

    store_col = "resolved_store_id" if "resolved_store_id" in work.columns else "store_id"
    reg_map = {}
    name_map = {}
    if store_master is not None and not store_master.empty:
        reg_map = dict(zip(store_master["store_id"].str.upper(), store_master["region"]))
        name_map = dict(zip(store_master["store_id"].str.upper(), store_master["store_name"]))

    # 1. Record-level critical/safety/compliance escalations
    reasons = [classify_escalation_reason(r) for r in work.itertuples(index=False)]
    work["is_crit_flag"] = [x[0] for x in reasons]
    work["crit_reason_val"] = [x[1] for x in reasons]

    crit_rows = work[work["is_crit_flag"]].copy()
    sev_rank = {"critical": 3, "high": 2, "medium": 1, "low": 0}
    crit_rows["sev_rank_val"] = crit_rows["severity"].astype(str).str.lower().map(sev_rank).fillna(0)
    crit_rows = crit_rows.sort_values(["sev_rank_val", "created_dt"], ascending=[False, False])

    record_escalations = []
    for r in crit_rows.itertuples(index=False):
        sid = getattr(r, store_col)
        sid_clean = None if pd.isna(sid) or str(sid).strip() == "" else str(sid).strip().upper()
        record_escalations.append(
            {
                "feedback_id": str(r.feedback_id),
                "week_start": str(r.week_start),
                "created_at": str(r.created_at),
                "store_id": sid_clean,
                "store_name": name_map.get(sid_clean, "Unknown") if sid_clean else "Unknown",
                "region": reg_map.get(sid_clean, "Unknown") if sid_clean else "Unknown",
                "channel": str(getattr(r, "channel", "")),
                "issue_type_id": str(r.issue_type_id),
                "issue_type": str(getattr(r, "issue_type", "")),
                "department": str(getattr(r, "department", "")),
                "domain": CRITICAL_DOMAINS.get(str(r.issue_type_id), "operational_critical"),
                "severity": str(r.severity),
                "escalation_reason": str(r.crit_reason_val),
                "text": str(r.text),
            }
        )

    # 2. Multi-store synchronized incident detection (causal weekly chain-level + store breadth)
    has_store = work[store_col].notna() & (work[store_col].astype(str).str.strip() != "")
    store_work = work[has_store & (~work["issue_type_id"].isin(NON_ISSUE))].copy()
    store_work["store_key"] = store_work[store_col].astype(str).str.upper()

    weeks = sorted(work["week_start"].unique())
    multi_store_incidents = []
    if len(weeks) >= 5 and not store_work.empty:
        # Per (issue, week) chain total & per-(store, issue, week) count
        chain_counts = (
            store_work.groupby(["issue_type_id", "week_start"])
            .size()
            .unstack(fill_value=0)
            .reindex(columns=weeks, fill_value=0)
        )
        store_issue_counts = (
            store_work.groupby(["store_key", "issue_type_id", "week_start"])
            .size()
            .unstack(fill_value=0)
            .reindex(columns=weeks, fill_value=0)
        )

        issue_names = dict(zip(work["issue_type_id"], work.get("issue_type", work["issue_type_id"])))
        issue_depts = dict(zip(work["issue_type_id"], work.get("department", "Store Ops")))

        target_indices = [weeks.index(as_of_week)] if (as_of_week and as_of_week in weeks) else list(range(4, len(weeks)))
        for idx in target_indices:
            if idx < 4:
                continue
            wk = weeks[idx]
            lo = max(0, idx - lookback_weeks)
            hist_chain = chain_counts.iloc[:, lo:idx].astype(float)
            cur_chain = chain_counts.iloc[:, idx].astype(float)
            mu = hist_chain.mean(axis=1)
            sd = hist_chain.std(axis=1, ddof=0).clip(lower=2.0)
            z_chain = (cur_chain - mu) / sd

            # Stores with >= 2 reports on that issue this week
            cur_si = store_issue_counts.iloc[:, idx]
            hist_si_mu = store_issue_counts.iloc[:, lo:idx].astype(float).mean(axis=1)

            for issue_id in chain_counts.index:
                z_val = float(z_chain.loc[issue_id])
                tot_val = int(cur_chain.loc[issue_id])
                base_val = float(mu.loc[issue_id])
                is_high_risk = issue_id in (SAFETY_ISSUES | COMPLIANCE_ISSUES)
                z_thresh = 2.5 if is_high_risk else 3.5

                if z_val < z_thresh or tot_val < max(6, int(1.8 * base_val)):
                    continue

                if issue_id not in cur_si.index.get_level_values(1):
                    continue
                sub_cur = cur_si.xs(issue_id, level=1)
                sub_mu = hist_si_mu.xs(issue_id, level=1)
                elevated = sub_cur[(sub_cur >= 2) & (sub_cur >= 2.0 * sub_mu.clip(lower=0.5))]
                if len(elevated) < min_stores:
                    continue

                ev_rows = store_work[
                    (store_work["week_start"] == wk)
                    & (store_work["issue_type_id"] == issue_id)
                    & (store_work["store_key"].isin(elevated.index))
                ]
                # Symptom-level matching across distinct elevated stores
                store_symptom_sets: dict[str, set[str]] = {}
                symptom_total_freq: Counter[str] = Counter()
                for row in ev_rows.itertuples(index=False):
                    txt_source = getattr(row, "clean_text", None) or getattr(row, "text", "")
                    toks = [t for t in SYMPTOM_TOK_RE.findall(str(txt_source).lower()) if t not in STOPWORDS]
                    bigrams = [f"{toks[k]} {toks[k+1]}" for k in range(len(toks) - 1)]
                    row_terms = set(toks + bigrams)
                    sid = str(row.store_key)
                    store_symptom_sets.setdefault(sid, set()).update(row_terms)
                    symptom_total_freq.update(row_terms)

                store_breadth: Counter[str] = Counter()
                for terms in store_symptom_sets.values():
                    store_breadth.update(terms)

                min_shared_stores = min(2, len(elevated))
                shared = [
                    (term, b_cnt, symptom_total_freq[term])
                    for term, b_cnt in store_breadth.items()
                    if b_cnt >= min_shared_stores
                ]
                shared.sort(key=lambda x: (-x[1], -x[2], -len(x[0])))
                if not shared:
                    continue

                top_terms = [t for t, _, _ in shared[:5]]
                top_store_breadth = int(shared[0][1])
                affected_regions = sorted({reg_map.get(s, "Unknown") for s in elevated.index} - {"Unknown"})
                multi_store_incidents.append(
                    {
                        "week_start": wk,
                        "issue_type_id": issue_id,
                        "issue_type": str(issue_names.get(issue_id, issue_id)),
                        "department": str(issue_depts.get(issue_id, "Store Ops")),
                        "domain": CRITICAL_DOMAINS.get(issue_id, "multi_store_incident"),
                        "severity": "critical" if (is_high_risk or len(elevated) >= 10) else "high",
                        "detection_basis": "category_spike_and_shared_symptom_text",
                        "matched_symptoms": top_terms,
                        "symptom_match_store_count": top_store_breadth,
                        "symptom_match_ratio": round(top_store_breadth / len(elevated), 3),
                        "affected_store_count": int(len(elevated)),
                        "affected_stores": sorted(elevated.index.tolist()),
                        "affected_regions": affected_regions,
                        "total_reports": tot_val,
                        "baseline_weekly_avg": round(base_val, 2),
                        "chain_z_score": round(z_val, 2),
                        "sample_evidence_ids": ev_rows["feedback_id"].astype(str).head(10).tolist(),
                        "sample_quotes": ev_rows["text"].astype(str).head(3).tolist(),
                    }
                )

    multi_store_incidents.sort(key=lambda x: (x["week_start"], x["chain_z_score"]), reverse=True)
    return {
        "summary": {
            "total_record_escalations": len(record_escalations),
            "critical_records": int(sum(1 for r in record_escalations if r["severity"] == "critical")),
            "safety_records": int(sum(1 for r in record_escalations if r["escalation_reason"] == "safety_policy")),
            "compliance_records": int(sum(1 for r in record_escalations if r["escalation_reason"] == "rbi_payment_compliance")),
            "multi_store_incident_count": len(multi_store_incidents),
        },
        "multi_store_incidents": multi_store_incidents,
        "record_escalations": record_escalations,
    }
