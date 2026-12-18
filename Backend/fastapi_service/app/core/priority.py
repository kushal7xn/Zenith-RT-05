SAFETY_ISSUE_IDS = frozenset({"IT04", "IT06", "IT08", "IT10", "IT16", "IT17", "IT18"})


def clamp(value: float | int | None, low: float = 0.0, high: float = 1.0) -> float:
    if value is None:
        return 0.0
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    if number != number:
        return 0.0
    return max(low, min(high, number))


def priority_score(
    severity: float | int | None,
    frequency: float | int | None,
    recency: float | int | None,
    impact: float | int | None,
) -> float:
    score = (
        0.35 * clamp(severity)
        + 0.30 * clamp(frequency)
        + 0.20 * clamp(recency)
        + 0.15 * clamp(impact)
    )
    return round(score, 6)


def safety_override(issue_type_id: str | None, safety_flag: bool | None = None) -> bool:
    if safety_flag is True:
        return True
    return (issue_type_id or "").strip().upper() in SAFETY_ISSUE_IDS
