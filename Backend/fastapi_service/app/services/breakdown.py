import asyncio
from time import monotonic

from app.api.dependencies import APIError
from app.core.breakdown import summarize
from app.services.postgrest import _count, _rows


async def breakdown_data(request):
    # Shared analytics only. Never cache tokens, profiles or feedback text.
    state = request.app.state
    if not hasattr(state, "breakdown_lock"):
        state.breakdown_lock = asyncio.Lock()
    async with state.breakdown_lock:
        if monotonic() < getattr(state, "breakdown_until", 0):
            return state.breakdown
        table = "classified_feedback"
        (total, _), (weeks, _), (flags, _) = await asyncio.gather(
            _count(request, table, {}),
            _rows(request, "week_calendar", "week_index,week_start,week_end",
                  {"order": "week_index.asc"}),
            _rows(request, "emerging_flags", "store_id,issue_type_id,as_of_week_start",
                  {"limit": "1000"}),
        )
        # Page by a stable unique ID to avoid the PostgREST row limit.
        async def page(offset):
            rows, _ = await _rows(
                request, table,
                "created_at,store_id,issue_type_id,issue_type,department,severity,safety_flag,escalate",
                {"order": "feedback_id.asc", "limit": "1000", "offset": str(offset)},
            )
            return rows

        rows = []
        for start in range(0, total, 8000):
            offsets = range(start, min(total, start + 8000), 1000)
            for batch in await asyncio.gather(*(page(i) for i in offsets)):
                rows.extend(batch)
        if len(rows) != total:
            raise APIError(503, "partial_data", "Incomplete feedback totals. Please retry.")
        state.breakdown = summarize(rows, weeks, flags)
        state.breakdown_until = monotonic() + 60
        return state.breakdown
