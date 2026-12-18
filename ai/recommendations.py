"""Engine 6: Evidence-Backed Actionable Recommendations & Weekly One-Page Regional Briefs.

Grounded strictly in data/issue_taxonomy.csv and real evidence records; avoids
inventing unsupported actions or facts.
"""

from __future__ import annotations

import pandas as pd

from department_router import COMPLIANCE_ISSUES, SAFETY_ISSUES

ACTION_PLAYBOOKS = {
    "IT01": "Open additional billing tills during peak hours; inspect POS scanner latency and deploy floor staff to queue-bust.",
    "IT02": "Rebalance shift roster across peak slots and arrange temporary cross-counter coverage for unstaffed aisles.",
    "IT03": "Conduct targeted floor refresher coaching on product location lookup, offer rules, and customer engagement.",
    "IT04": "Escalate immediately to HR & Store Manager; interview shift witnesses/review CCTV and initiate disciplinary inquiry.",
    "IT05": "Log HR welfare ticket for payroll/incentive/roster review and respond to store staff within SLA.",
    "IT06": "Dispatch pest-control & deep-sanitation team immediately; audit bakery/fresh prep areas and washroom hygiene logs.",
    "IT07": "Clear aisle obstructions/cartons immediately; restack shelves, replace broken trolleys, and restore bay signage.",
    "IT08": "Cordon off hazard immediately (wet-floor signage, isolate exposed wiring, clear fire exits) and log safety sign-off.",
    "IT09": "Contain water drip/seepage away from stock, protect electrical fixtures, and dispatch facilities team for roof/duct repair.",
    "IT10": "Inspect freezer/chiller compressor & temperature logs immediately; quarantine thawed dairy/frozen stock and call AMC.",
    "IT11": "Log urgent maintenance ticket for broken AC/lift/scale/POS equipment and deploy backup unit where available.",
    "IT12": "Audit checkout carry-bag billing prompts and retrain cashiers on fragile-item separation during bagging.",
    "IT13": "Review parking marshalling, ramp access, and strict adherence to published store opening/closing timings.",
    "IT14": "Trigger emergency replenishment check with Supply Chain; verify DC dispatch, safety stock, and shelf-fill discipline.",
    "IT15": "Cull spoiled/stale produce immediately, review cold-room/crate rotation, and flag batch quality to Supply Chain.",
    "IT16": "Execute immediate FEFO shelf sweep across affected category; pull expired/near-expiry stock and audit receiving checks.",
    "IT17": "Quarantine affected product batch/lot immediately, inspect adjacent stock, and escalate supplier QA investigation.",
    "IT18": "Pull mislabelled items from display immediately; verify allergen/veg-dot declarations with Merchandising QA.",
    "IT19": "Audit shelf price tags against POS master pricing in the affected bay and replace outdated tags immediately.",
    "IT20": "Verify promo/BOGO configuration in POS and digital channels; honor valid advertised offers at customer service desk.",
    "IT21": "Collect sample from Saffron Select / Saffron Kitchen batch and submit quality/packaging report to Merchandising.",
    "IT22": "Log local assortment demand gap to Merchandising category team for regional range review.",
    "IT23": "Audit last-mile slot dispatch bottlenecks with Supply Chain and proactively update delayed customers.",
    "IT24": "Audit dark-store/picker packing checklist and disallow unapproved substitutions; resolve missing-item claims.",
    "IT25": "Enforce cushioned/upright liquid & egg packaging SOPs with delivery partners and process damage replacements.",
    "IT26": "Escalate app/OTP/checkout failure logs to Digital Engineering for hotfix and monitor recovery across stores.",
    "IT27": "Reconcile failed UPI/card debits immediately with Digital Payments ops to meet RBI turnaround-time compliance.",
    "IT28": "Clear pending refund/return queue with Digital Ops and share transaction reference updates with customers.",
    "IT29": "Audit Saffron Rewards loyalty accrual & coupon redemption rules in Digital CRM and credit verified missing points.",
    "IT30": "Retrain cashier on single-scan/tare-weight verification and issue immediate overcharge correction.",
}

ESCALATION_RULES = {
    "P0_IMMEDIATE": {
        "sla_hours": 4,
        "criteria": "Critical severity, any of the 7 safety categories (IT04, IT06, IT08, IT10, IT16, IT17, IT18), or critical multi-store incident.",
    },
    "P1_HIGH_PRIORITY": {
        "sla_hours": 24,
        "criteria": "High severity, RBI payment/compliance failures (IT27), or active store-level emerging issue flag.",
    },
    "P2_WEEKLY_ACTION": {
        "sla_hours": 168,
        "criteria": "Recurring medium/low operational issues ranked in weekly regional Top-5.",
    },
}

SEV_RANK = {"critical": 3, "high": 2, "medium": 1, "low": 0}


def assign_priority(issue_type_id: str, severity: str, is_emerging: bool = False, is_multi_store: bool = False) -> tuple[str, int]:
    """Return (priority_tier, sla_hours) using defined escalation rules."""
    sev = str(severity).lower()
    if sev == "critical" or issue_type_id in SAFETY_ISSUES or (is_multi_store and sev == "critical"):
        return "P0", 4
    if sev == "high" or issue_type_id in COMPLIANCE_ISSUES or is_emerging or is_multi_store:
        return "P1", 24
    return "P2", 168


def resolve_assignee(scope: str, owner_function: str, issue_type_id: str, priority: str) -> dict:
    """Explicitly route responsibility to Store Manager, Regional Lead, or HQ Function Lead."""
    if scope == "multi_store":
        return {
            "owner_tier": "HQ_FUNCTION_LEAD",
            "assignee_role": f"HQ {owner_function} Lead",
        }
    if scope == "store_emerging" or (scope == "single_store" and priority == "P0"):
        co_owner = "HR Lead" if issue_type_id == "IT04" else "Regional Ops Lead"
        return {
            "owner_tier": "STORE_MANAGER_AND_REGIONAL_OPS",
            "assignee_role": f"Store Manager + {co_owner}",
        }
    if scope.startswith("region_"):
        return {
            "owner_tier": "REGIONAL_FUNCTION_LEAD",
            "assignee_role": f"Regional {owner_function} Lead",
        }
    return {
        "owner_tier": "STORE_MANAGER",
        "assignee_role": "Store Manager",
    }


def recommend_for_record(
    issue_type_id: str,
    issue_type: str,
    owner_function: str,
    severity: str,
    actionable: int,
    evidence_text: str,
) -> dict:
    """Generate a single-record recommendation (for live predict_feedback)."""
    is_urgent_issue = (
        issue_type_id in SAFETY_ISSUES
        or issue_type_id in COMPLIANCE_ISSUES
        or str(severity).lower() in {"high", "critical"}
    )
    if issue_type_id.startswith("NI") or (int(actionable) == 0 and not is_urgent_issue):
        return {
            "owner_function": "None (not actionable)",
            "owner_tier": "NONE",
            "assignee_role": "None",
            "priority": "NONE",
            "sla_hours": None,
            "recommended_action": "No operational action required; retain for trend & sentiment monitoring.",
            "evidence": [evidence_text[:240]],
        }
    priority, sla = assign_priority(issue_type_id, severity)
    routing = resolve_assignee("single_store", owner_function, issue_type_id, priority)
    action = ACTION_PLAYBOOKS.get(
        issue_type_id,
        f"Review '{issue_type}' with {owner_function} lead and resolve root cause at affected store.",
    )
    return {
        "owner_function": owner_function,
        "owner_tier": routing["owner_tier"],
        "assignee_role": routing["assignee_role"],
        "priority": priority,
        "sla_hours": sla,
        "recommended_action": action,
        "evidence": [evidence_text[:240]],
    }


def _format_regional_brief_markdown(region_data: dict, reg_actions: list[dict]) -> str:
    """Render a concise one-page weekly brief in Markdown for a single region."""
    reg = region_data["region"]
    wk = region_data["week_start"]
    lines = [
        f"# Weekly Voice-of-Store Brief — {reg} Region (Week of {wk})",
        "",
        f"- **Regional Health Score:** {region_data['health_score']}/100 | "
        f"**Feedback:** {region_data['total_feedback']} | "
        f"**Actionable:** {region_data['actionable_count']} | "
        f"**High/Critical:** {region_data['high_or_critical_count']} | "
        f"**Avg Sentiment:** {region_data['avg_sentiment']:+.3f}",
        "",
        "## Top 5 Issues",
        "| # | Issue | Owner | Count (WoW) | Trend | Affected Stores |",
        "|---|---|---|---|---|---|",
    ]
    for idx, item in enumerate(region_data.get("top_5_issues", []), 1):
        stores_str = ", ".join(f"{s['store_name']} ({s['count']})" for s in item["affected_stores"][:3])
        lines.append(
            f"| {idx} | {item['issue_type_id']}: {item['issue_type']} | {item['owner_function']} | "
            f"{item['count']} ({item['delta']:+d}) | {item['trend_arrow']} | {stores_str} |"
        )

    lines.extend(["", "## Supporting Evidence Quotes"])
    for item in region_data.get("top_5_issues", [])[:5]:
        if item["evidence_quotes"]:
            q = item["evidence_quotes"][0]
            lines.append(f"- **{item['issue_type_id']}** (`{q['feedback_id']}`, {q['store_id']}, {q['severity']}): \"{q['text']}\"")

    lines.extend(["", "## Emerging & Multi-Store Alerts"])
    em = region_data.get("emerging_incidents", [])
    ms = region_data.get("multi_store_incidents", [])
    if not em and not ms:
        lines.append("- No active emerging or multi-store alerts in this region this week.")
    for e in em:
        lines.append(f"- **[EMERGING]** {e['store_name']} (`{e['store_id']}`) — {e['issue_type_id']} (conf {e['confidence']}, evidence: {', '.join(e['evidence_feedback_ids'][:3])})")
    for m in ms:
        lines.append(f"- **[MULTI-STORE {m['severity'].upper()}]** {m['issue_type_id']}: {m['issue_type']} across {m['affected_store_count']} stores (z={m['chain_z_score']})")

    lines.extend(["", "## Prioritized Action Plan"])
    for a in reg_actions[:6]:
        lines.append(
            f"- **[{a['priority']} | SLA {a['sla_hours']}h | {a['assignee_role']} ({a['owner_function']})]** "
            f"{a['issue_type_id']}: {a['recommended_action']}"
        )

    return "\n".join(lines)


def generate_recommendations(
    enriched_df: pd.DataFrame,
    critical_dict: dict,
    emerging_flags: pd.DataFrame | None,
    regional_analytics: dict,
    taxonomy_df: pd.DataFrame,
    week_start: str | None = None,
) -> dict:
    """Generate prioritized action items and one-page weekly regional briefs."""
    target_week = week_start or regional_analytics.get("week_start")
    tax_map = {
        str(r.issue_type_id): {
            "issue_type": str(r.issue_type),
            "owner_function": str(r.owner_function),
            "floor": str(r.policy_severity_floor or "low"),
        }
        for r in taxonomy_df.itertuples(index=False)
    }

    fb_lookup = enriched_df.set_index("feedback_id") if "feedback_id" in enriched_df.columns else pd.DataFrame()
    action_items = []

    # 1. Multi-store critical incidents
    for m in (critical_dict or {}).get("multi_store_incidents", []):
        if target_week and m["week_start"] != target_week:
            continue
        iid = m["issue_type_id"]
        prio, sla = assign_priority(iid, m["severity"], is_multi_store=True)
        routing = resolve_assignee("multi_store", m["department"], iid, prio)
        action_items.append(
            {
                "week_start": m["week_start"],
                "scope": "multi_store",
                "region": ", ".join(m.get("affected_regions", [])) or "Chain-Wide",
                "issue_type_id": iid,
                "issue_description": m["issue_type"],
                "severity": m["severity"],
                "owner_function": m["department"],
                "owner_tier": routing["owner_tier"],
                "assignee_role": routing["assignee_role"],
                "priority": prio,
                "sla_hours": sla,
                "affected_stores": m["affected_stores"],
                "evidence_feedback_ids": m["sample_evidence_ids"],
                "evidence_quotes": m["sample_quotes"],
                "recommended_action": ACTION_PLAYBOOKS.get(iid, f"Escalate multi-store {m['issue_type']} to {m['department']}."),
            }
        )

    # 2. Emerging store-level alerts
    if emerging_flags is not None and not emerging_flags.empty:
        ef = emerging_flags if not target_week else emerging_flags[emerging_flags["as_of_week_start"] == target_week]
        for r in ef.itertuples(index=False):
            iid = str(r.issue_type_id)
            meta = tax_map.get(iid, {"issue_type": iid, "owner_function": "Store Ops", "floor": "medium"})
            ev_ids = [x.strip() for x in str(r.evidence_feedback_ids).split(";") if x.strip()]
            quotes = []
            max_sev = meta["floor"]
            if not fb_lookup.empty:
                matched = fb_lookup.loc[fb_lookup.index.intersection(ev_ids)]
                if not matched.empty:
                    quotes = matched["text"].astype(str).head(3).tolist()
                    max_sev = max(matched["severity"].astype(str).tolist(), key=lambda s: SEV_RANK.get(s.lower(), 0))
            prio, sla = assign_priority(iid, max_sev, is_emerging=True)
            routing = resolve_assignee("store_emerging", meta["owner_function"], iid, prio)
            action_items.append(
                {
                    "week_start": str(r.as_of_week_start),
                    "scope": "store_emerging",
                    "region": "Store-Specific",
                    "issue_type_id": iid,
                    "issue_description": meta["issue_type"],
                    "severity": max_sev,
                    "owner_function": meta["owner_function"],
                    "owner_tier": routing["owner_tier"],
                    "assignee_role": routing["assignee_role"],
                    "priority": prio,
                    "sla_hours": sla,
                    "affected_stores": [str(r.store_id)],
                    "evidence_feedback_ids": ev_ids,
                    "evidence_quotes": quotes,
                    "recommended_action": ACTION_PLAYBOOKS.get(iid, f"Investigate emerging {meta['issue_type']} at {r.store_id}."),
                }
            )

    # 3. Regional Top-5 operational actions + Weekly Briefs
    weekly_briefs = {}
    for region, rdata in regional_analytics.get("regions", {}).items():
        active_multi_sev = {m["issue_type_id"]: m["severity"] for m in rdata.get("multi_store_incidents", [])}
        active_em_ids = {e["issue_type_id"] for e in rdata.get("emerging_incidents", [])}
        reg_actions = []
        for item in rdata.get("top_5_issues", []):
            iid = item["issue_type_id"]
            is_ms = iid in active_multi_sev
            is_em = iid in active_em_ids
            eff_sev = active_multi_sev[iid] if is_ms and SEV_RANK.get(active_multi_sev[iid], 0) > SEV_RANK.get(item["max_severity"], 0) else item["max_severity"]
            prio, sla = assign_priority(iid, eff_sev, is_emerging=is_em, is_multi_store=is_ms)
            scope_val = f"region_{region.lower()}"
            routing = resolve_assignee(scope_val, item["owner_function"], iid, prio)
            act = {
                "week_start": rdata["week_start"],
                "scope": scope_val,
                "region": region,
                "issue_type_id": iid,
                "issue_description": item["issue_type"],
                "severity": eff_sev,
                "owner_function": item["owner_function"],
                "owner_tier": routing["owner_tier"],
                "assignee_role": routing["assignee_role"],
                "priority": prio,
                "sla_hours": sla,
                "affected_stores": [s["store_id"] for s in item["affected_stores"]],
                "evidence_feedback_ids": [q["feedback_id"] for q in item["evidence_quotes"]],
                "evidence_quotes": [q["text"] for q in item["evidence_quotes"]],
                "recommended_action": ACTION_PLAYBOOKS.get(iid, f"Resolve {item['issue_type']} across {region} stores."),
            }
            reg_actions.append(act)
            action_items.append(act)

        prio_rank_reg = {"P0": 0, "P1": 1, "P2": 2}
        reg_actions.sort(key=lambda a: prio_rank_reg.get(a["priority"], 9))
        weekly_briefs[region] = {
            **rdata,
            "recommended_actions": reg_actions,
            "markdown_brief": _format_regional_brief_markdown(rdata, reg_actions),
        }

    prio_rank = {"P0": 0, "P1": 1, "P2": 2}
    action_items.sort(key=lambda a: (prio_rank.get(a["priority"], 9), -len(a["affected_stores"])))

    return {
        "week_start": target_week,
        "escalation_rules": ESCALATION_RULES,
        "action_items": action_items,
        "weekly_briefs": weekly_briefs,
    }
