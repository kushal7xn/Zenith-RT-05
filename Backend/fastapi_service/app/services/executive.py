from collections import Counter
from datetime import datetime, timezone

from app.services.postgrest import _rows
from app.services.triage import triage


async def executive_summary(request, store_id):
    scope = {"store_id": f"eq.{store_id}"} if store_id else {}
    statuses = Counter()
    modes = Counter(voice=0, text=0)
    languages = Counter()
    categories = Counter()
    urgency = Counter(Low=0, Medium=0, High=0)
    cursor = {}
    while True:
        tickets, _ = await _rows(request, "issue_resolutions", "id,feedback_id,store_id,status",
                                 {**scope, **cursor, "order": "id.asc", "limit": "50"})
        if not tickets:
            break
        ids = ",".join(t["feedback_id"] for t in tickets)
        records, _ = await _rows(
            request, "classified_feedback",
            "feedback_id,store_id,text,rating,severity,safety_flag,escalate,"
            "input_mode,source_language,original_transcript,translated_text",
            {**scope, "feedback_id": f"in.({ids})"},
        )
        index = {(r["store_id"], r["feedback_id"]): r for r in records}
        for ticket in tickets:
            statuses[ticket["status"]] += 1
            row = index.get((ticket["store_id"], ticket["feedback_id"]))
            if not row:
                modes["unknown"] += 1
                languages["unspecified"] += 1
                continue
            modes[row.get("input_mode") or "text"] += 1
            languages[row.get("source_language") or "unspecified"] += 1
            item = triage(row)
            categories[item["category"]] += 1
            urgency[item["urgency"]] += 1
        if len(tickets) < 50:
            break
        cursor = {"id": "gt." + tickets[-1]["id"]}
    score = urgency["Low"] + 2 * urgency["Medium"] + 3 * urgency["High"]
    return dict(generated_at=datetime.now(timezone.utc).isoformat(), store_id=store_id or "all",
                total_tickets=sum(statuses.values()), status_counts=dict(statuses),
                input_modes=dict(modes), languages=dict(languages),
                top_categories=dict(categories.most_common()), urgency_counts=dict(urgency),
                average_urgency=round(score / sum(urgency.values()), 2) if sum(urgency.values()) else None,
                missing_feedback=modes["unknown"])
