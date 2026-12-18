"""Whole-dataset counts, independent of the paginated action feed."""
from collections import Counter, defaultdict
from datetime import date, timedelta


def summarize(rows, weeks, flags):
    issues = {}
    stores = Counter()
    levels = Counter()
    by_week = defaultdict(Counter)
    occurrences = Counter()
    priority = {"critical": 4, "high": 3, "medium": 2, "low": 1}
    calendar = {}
    for week in weeks:
        start = date.fromisoformat(week["week_start"])
        end = date.fromisoformat(week["week_end"])
        for day in range((end - start).days + 1):
            calendar[str(start + timedelta(days=day))] = str(start)

    for row in rows:
        key = row["issue_type_id"]
        store = row["store_id"]
        level = row["severity"] or "unknown"
        levels[level] += 1
        if store:
            stores[store] += 1
        week = calendar.get(str(row["created_at"])[:10])
        if week:
            by_week[week][level] += 1
            occurrences[week, store, key] += 1
        issue = issues.setdefault(key, {
            "id": key, "name": row["issue_type"] or key or "Unclassified",
            "department": row["department"], "stores": set(), "count": 0,
            "safety": 0, "escalated": 0, "severity": level,
        })
        issue["count"] += 1
        issue["safety"] += int(bool(row["safety_flag"]))
        issue["escalated"] += int(bool(row["escalate"]))
        if store:
            issue["stores"].add(store)
        if priority.get(level, 0) > priority.get(issue["severity"], 0):
            issue["severity"] = level

    for issue in issues.values():
        issue["stores"] = len(issue["stores"])
    ranked = sorted(issues.values(), key=lambda i: (
        -i["safety"], -i["escalated"], -i["count"], i["name"]
    ))
    changes = []
    starts = {w["week_start"] for w in weeks}
    for flag in flags:
        start = flag["as_of_week_start"]
        previous = str(date.fromisoformat(start) - timedelta(days=7))
        pair = flag["store_id"], flag["issue_type_id"]
        changes.append({
            **flag,
            "current": occurrences[(start, *pair)] if start in starts else None,
            "previous": occurrences[(previous, *pair)] if previous in starts else None,
        })
    return {
        "issues": ranked, "stores": dict(stores), "levels": dict(levels),
        "changes": changes,
        "weeks": [
            {**w, "volume": sum(by_week[w["week_start"]].values()),
             "critical": by_week[w["week_start"]]["critical"],
             "high": by_week[w["week_start"]]["high"]}
            for w in weeks
        ],
    }
