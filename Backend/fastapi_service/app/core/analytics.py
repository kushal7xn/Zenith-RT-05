# Apply this order in PostgREST before limiting the result set.
ESCALATION_ORDER = "safety_flag.desc.nullslast,escalate.desc.nullslast,confidence.desc.nullslast"


def evidence_ids_for(value: object) -> list[str]:
    return [part.strip() for part in str(value or "").split(";") if part.strip()]


def weekly_metrics(volume, previous_volume, severity_counts, taxonomy_rows, issue_counts):
    severities = [
        {"severity": level, "count": result[0]}
        for level, result in zip(("critical", "high", "medium", "low"), severity_counts)
    ]
    issues = sorted(
        [
            {"issue_type_id": row["issue_type_id"], "issue_type": row["issue_type"], "count": result[0]}
            for row, result in zip(taxonomy_rows, issue_counts)
        ],
        key=lambda item: item["count"] or 0,
        reverse=True,
    )
    return {
        "volume": volume,
        "previous_volume": previous_volume,
        "week_over_week_delta": volume - previous_volume if volume is not None and previous_volume is not None else None,
        "severities": severities,
        "issues": issues[:10],
    }
