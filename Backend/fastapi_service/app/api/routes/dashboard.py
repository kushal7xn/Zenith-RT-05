import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.dependencies import (
    APIError,
    AuthenticatedUser,
    bearer_scheme,
    require_authenticated_user,
    require_dashboard_access,
)
from app.core.analytics import ESCALATION_ORDER, evidence_ids_for, weekly_metrics
from app.schemas.api import SuccessEnvelope
from app.services.breakdown import breakdown_data
from app.services.executive import executive_summary
from app.services.image_storage import attach_image_urls
from app.services.postgrest import _count, _rows
from app.services.triage import triage

router = APIRouter(tags=["dashboard"], dependencies=[Depends(require_dashboard_access)])
CLASSIFIED_FIELDS = (
    "feedback_id,channel,created_at,store_id,rating,text,clean_text,"
    "issue_type_id,issue_type,department,severity,actionable,"
    "confidence,safety_flag,escalate,input_mode,source_language,original_transcript,translated_text"
)
STORE_FIELDS = (
    "store_id,store_name,city,state,region,format,size_sqft,"
    "avg_weekly_footfall,opened_date"
)
TAXONOMY_FIELDS = (
    "issue_type_id,issue_type,description,owner_function,policy_severity_floor,"
    "policy_reason,is_actionable_category,examples"
)
WEEK_FIELDS = "week_index,week_start,week_end,labelled_period"
VALID_SORTS = {
    "created_at.desc",
    "created_at.asc",
    "confidence.desc",
    "confidence.asc",
    "severity.desc",
    ESCALATION_ORDER,
    "escalate.desc,confidence.desc",
}


async def _store_ids_for_region(request: Request, region: str) -> list[str]:
    rows, _ = await _rows(
        request,
        "stores",
        "store_id",
        {"region": f"eq.{region}", "limit": "1000"},
    )
    return [str(row["store_id"]) for row in rows if row.get("store_id") is not None]


async def _week(request: Request, week_index: int) -> dict[str, object] | None:
    rows, _ = await _rows(
        request,
        "week_calendar",
        WEEK_FIELDS,
        {"week_index": f"eq.{week_index}", "limit": "1"},
    )
    return rows[0] if rows else None


async def _enrich(
    request: Request, user: AuthenticatedUser,
    rows: list[dict[str, object]],
) -> list[dict[str, object]]:
    store_ids = sorted({str(r["store_id"]) for r in rows if r.get("store_id") is not None})
    issue_ids = sorted({
        str(r["issue_type_id"]) for r in rows if r.get("issue_type_id") is not None
    })
    stores: dict[str, dict[str, object]] = {}
    taxonomy: dict[str, dict[str, object]] = {}
    if store_ids:
        values = ",".join(store_ids)
        store_rows, _ = await _rows(
            request, "stores", STORE_FIELDS, {"store_id": f"in.({values})", "limit": "1000"}
        )
        stores = {str(r["store_id"]): r for r in store_rows if r.get("store_id") is not None}
    if issue_ids:
        values = ",".join(issue_ids)
        tax_rows, _ = await _rows(
            request,
            "issue_taxonomy",
            TAXONOMY_FIELDS,
            {"issue_type_id": f"in.({values})", "limit": "1000"},
        )
        taxonomy = {
            str(r["issue_type_id"]): r for r in tax_rows if r.get("issue_type_id") is not None
        }
    enriched = [
        {
            **row,
            **({"triage": triage(row)} if row.get("feedback_id") else {}),
            "store": stores.get(str(row.get("store_id"))),
            "taxonomy": taxonomy.get(str(row.get("issue_type_id"))),
        }
        for row in rows
    ]
    await attach_image_urls(
        request.app.state.http_client, request.app.state.settings,
        [r for r in enriched if r.get("feedback_id") and
         (user.profile.role == "admin" or r.get("store_id") == user.profile.store_id)],
    )
    return enriched


@router.get("/executive-summary")
async def export_summary(request: Request, response: Response, user: AuthenticatedUser,
                         store_id: str | None = Query(None, pattern=r"^[A-Za-z0-9_-]+$")):
    if user.profile.role == "manager":
        assigned = user.profile.store_id
        if not assigned or (store_id and store_id != assigned):
            raise APIError(403, "forbidden", "Only your assigned store can be exported.")
        store_id = assigned
    response.headers["Cache-Control"] = "private, no-store"
    return SuccessEnvelope(data=await executive_summary(request, store_id), message="Executive summary.")


@router.get("/overview")
async def overview(request: Request, user: AuthenticatedUser) -> SuccessEnvelope[dict[str, object]]:
    table = "classified_feedback"
    total_task = _count(request, table, {})
    critical_task = _count(request, table, {"severity": "eq.critical"})
    high_task = _count(request, table, {"severity": "eq.high"})
    safety_task = _count(request, table, {"safety_flag": "eq.true"})
    weeks, week_status = await _rows(
        request, "week_calendar", WEEK_FIELDS, {"order": "week_index.desc", "limit": "26"}
    )
    weeks = list(reversed(weeks))
    trend_tasks = [
        _count(
            request,
            table,
            {
                "created_at": f"gte.{week['week_start']}",
                "and": f"(created_at.lte.{week['week_end']})",
            },
        )
        for week in weeks
    ]
    stores, store_status = await _rows(
        request, "stores", STORE_FIELDS, {"order": "store_name.asc", "limit": "100"}
    )
    regions = sorted({str(s["region"]) for s in stores if s.get("region")})
    region_tasks = []
    for region in regions:
        ids = [str(s["store_id"]) for s in stores if s.get("region") == region]
        region_tasks.append(
            _count(
                request,
                table,
                {"store_id": f"in.({','.join(ids)})"} if ids else {"store_id": "is.null"},
            )
        )
    alerts, alert_status = await _rows(
        request,
        table,
        CLASSIFIED_FIELDS,
        {
            "order": ESCALATION_ORDER,
            "limit": "10",
        },
    )
    (total, total_status), (critical, _), (high, _), (safety, _), trend_counts, region_counts = await asyncio.gather(
        total_task,
        critical_task,
        high_task,
        safety_task,
        asyncio.gather(*trend_tasks),
        asyncio.gather(*region_tasks),
    )
    trends = [
        {**week, "feedback_count": count}
        for week, (count, _) in zip(weeks, trend_counts)
    ]
    region_comparisons = [
        {"region": region, "feedback_count": count}
        for region, (count, _) in zip(regions, region_counts)
    ]
    return SuccessEnvelope(
        data={
            "total_feedback": total,
            "critical_count": critical,
            "high_count": high,
            "safety_count": safety,
            "emerging_incident_count": (await _count(request, "emerging_flags", {}))[0],
            "trends": trends,
            "regions": region_comparisons,
            "stores": stores,
            "alerts": await _enrich(request, user, alerts),
            "status": "ok" if total_status == "ok" else total_status,
            "calendar_status": week_status,
            "store_status": store_status,
            "alerts_status": alert_status,
        },
        message="Overview analytics.",
    )


@router.get("/feedback")
async def feedback_feed(
    request: Request, user: AuthenticatedUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    search: str | None = Query(default=None, max_length=200),
    store_id: str | None = None,
    store: str | None = None,
    region: str | None = None,
    channel: str | None = None,
    issue_type_id: str | None = None,
    severity: str | None = None,
    actionable: int | None = Query(default=None, ge=0, le=1),
    safety_flag: bool | None = None,
    safety: bool | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    week_index: int | None = None,
    sort: str = "created_at.desc",
) -> SuccessEnvelope[dict[str, object]]:
    params: dict[str, str] = {}
    actual_store = store_id or store
    if actual_store:
        params["store_id"] = f"eq.{actual_store}"
    if region:
        ids = await _store_ids_for_region(request, region)
        if not ids:
            return SuccessEnvelope(
                data={"items": [], "total": 0, "limit": limit, "offset": offset, "status": "ok"},
                message="No stores match this region.",
            )
        params["store_id"] = f"in.({','.join(ids)})"
    for name, value in (
        ("channel", channel),
        ("issue_type_id", issue_type_id),
        ("severity", severity),
    ):
        if value:
            params[name] = f"eq.{value}"
    if actionable is not None:
        params["actionable"] = f"eq.{actionable}"
    selected_safety = safety_flag if safety_flag is not None else safety
    if selected_safety is not None:
        params["safety_flag"] = f"eq.{str(selected_safety).lower()}"
    if search:
        term = "".join(c for c in search if c not in "(),.*")
        if term:
            params["text"] = f"ilike.*{term}*"
    if week_index is not None:
        selected_week = await _week(request, week_index)
        if selected_week:
            start_date = str(selected_week["week_start"])
            end_date = str(selected_week["week_end"])
        else:
            return SuccessEnvelope(
                data={"items": [], "total": 0, "limit": limit, "offset": offset, "status": "ok"},
                message="Week not found.",
            )
    if start_date:
        params["created_at"] = f"gte.{start_date}"
    if end_date:
        existing = params.get("created_at")
        params["and"] = (
            f"(created_at.gte.{start_date},created_at.lte.{end_date})"
            if existing
            else f"(created_at.lte.{end_date})"
        )
        params.pop("created_at", None) if start_date else None
    order = sort if sort in VALID_SORTS else "created_at.desc"
    count, count_status = await _count(request, "classified_feedback", params)
    query = {**params, "order": order, "limit": str(limit), "offset": str(offset)}
    rows, status = await _rows(request, "classified_feedback", CLASSIFIED_FIELDS, query)
    return SuccessEnvelope(
        data={
            "items": await _enrich(request, user, rows),
            "total": count,
            "limit": limit,
            "offset": offset,
            "status": status if status != "ok" else count_status,
        },
        message="Paginated feedback feed.",
    )


@router.get("/feedback/{feedback_id}")
async def feedback_detail(
    feedback_id: str,
    request: Request, user: AuthenticatedUser,
) -> SuccessEnvelope[dict[str, object]]:
    rows, status = await _rows(
        request,
        "classified_feedback",
        CLASSIFIED_FIELDS,
        {"feedback_id": f"eq.{feedback_id}", "limit": "1"},
    )
    items = await _enrich(request, user, rows)
    return SuccessEnvelope(
        data={"item": items[0] if items else None, "status": status},
        message="Feedback detail.",
    )


@router.get("/emerging")
async def emerging(request: Request, user: AuthenticatedUser) -> SuccessEnvelope[dict[str, object]]:
    flags, status = await _rows(
        request,
        "emerging_flags",
        "as_of_week_start,store_id,issue_type_id,confidence,evidence_feedback_ids",
        {"order": "as_of_week_start.desc,confidence.desc", "limit": "100"},
    )
    enriched = await _enrich(request, user, flags)
    evidence_ids = []
    for row in flags:
        evidence_ids.extend(evidence_ids_for(row.get("evidence_feedback_ids")))
    evidence_ids = list(dict.fromkeys(evidence_ids))[:1000]
    evidence: list[dict[str, object]] = []
    if evidence_ids:
        evidence, _ = await _rows(
            request,
            "classified_feedback",
            CLASSIFIED_FIELDS,
            {"feedback_id": f"in.({','.join(evidence_ids)})", "limit": "1000"},
        )
    evidence_by_id = {str(row["feedback_id"]): row for row in evidence}
    for item in enriched:
        ids = evidence_ids_for(item.get("evidence_feedback_ids"))
        item["evidence_ids"] = ids
        item["evidence"] = [evidence_by_id[i] for i in ids if i in evidence_by_id]
    return SuccessEnvelope(data={"items": enriched, "status": status}, message="Emerging incidents.")


@router.get("/actions")
@router.get("/escalations")
async def actions(request: Request, user: AuthenticatedUser) -> SuccessEnvelope[dict[str, object]]:
    rows, status = await _rows(
        request,
        "classified_feedback",
        CLASSIFIED_FIELDS,
        {
            "actionable": "eq.1",
            "order": ESCALATION_ORDER,
            "limit": "100",
        },
    )
    return SuccessEnvelope(
        data={"items": await _enrich(request, user, rows), "status": status},
        message="Safety-prioritized action center.",
    )


directory = APIRouter(tags=["store directory"])


@directory.get("/stores")
async def stores(
    request: Request, response: Response, manager_availability: bool = False, credentials=Depends(bearer_scheme)
) -> SuccessEnvelope[dict[str, object]]:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    fields = "store_id,store_name"
    if "authorization" in request.headers:
        user = await require_authenticated_user(request, credentials)
        if user.profile.role in ("manager", "admin"):
            fields = STORE_FIELDS
    rows, status = await _rows(
        request, "stores", fields, {"order": "store_name.asc", "limit": "1000"}
    )
    if manager_availability:
        assigned, _ = await _rows(request, "profiles", "store_id", {
            "role": "eq.manager", "account_status": "eq.active", "limit": "1000",
        })
        occupied = {m["store_id"] for m in assigned}
        for row in rows:
            row["manager_assigned"] = row["store_id"] in occupied
    return SuccessEnvelope(data={"items": rows, "status": status}, message="Stores.")


@router.get("/taxonomy")
async def taxonomy(request: Request) -> SuccessEnvelope[dict[str, object]]:
    rows, status = await _rows(
        request,
        "issue_taxonomy",
        TAXONOMY_FIELDS,
        {"order": "issue_type_id.asc", "limit": "1000"},
    )
    return SuccessEnvelope(data={"items": rows, "status": status}, message="Issue taxonomy.")


@router.get("/weeks")
async def weeks(request: Request) -> SuccessEnvelope[dict[str, object]]:
    rows, status = await _rows(
        request, "week_calendar", WEEK_FIELDS, {"order": "week_index.asc", "limit": "1000"}
    )
    return SuccessEnvelope(data={"items": rows, "status": status}, message="Week calendar.")


@router.get("/weekly-report")
async def weekly_report(
    request: Request,
    week_index: int | None = None,
) -> SuccessEnvelope[dict[str, object]]:
    weeks, week_status = await _rows(
        request, "week_calendar", WEEK_FIELDS, {"order": "week_index.desc", "limit": "1000"}
    )
    if not weeks:
        return SuccessEnvelope(
            data={"week": None, "volume": 0, "previous_volume": 0, "severities": [], "issues": [], "status": week_status},
            message="No calendar weeks are available.",
        )
    selected = next((w for w in weeks if w["week_index"] == week_index), None) if week_index is not None else weeks[0]
    if selected is None:
        return SuccessEnvelope(
            data={"week": None, "volume": 0, "previous_volume": 0, "severities": [], "issues": [], "status": "week_not_found"},
            message="Requested week was not found.",
        )
    sorted_weeks = sorted(weeks, key=lambda w: int(w["week_index"]))
    index = sorted_weeks.index(selected)
    start, end = str(selected["week_start"]), str(selected["week_end"])
    where = {"and": f"(created_at.gte.{start},created_at.lte.{end})"}
    volume_task = _count(request, "classified_feedback", where)
    severity_tasks = [
        _count(request, "classified_feedback", {**where, "severity": f"eq.{level}"})
        for level in ("critical", "high", "medium", "low")
    ]
    taxonomy_rows, taxonomy_status = await _rows(
        request, "issue_taxonomy", "issue_type_id,issue_type", {"limit": "1000"}
    )
    issue_tasks = [
        _count(
            request,
            "classified_feedback",
            {**where, "issue_type_id": f"eq.{row['issue_type_id']}"},
        )
        for row in taxonomy_rows
    ]
    previous_volume = 0
    if index > 0:
        previous = sorted_weeks[index - 1]
        previous_volume, _ = await _count(
            request,
            "classified_feedback",
            {"and": f"(created_at.gte.{previous['week_start']},created_at.lte.{previous['week_end']})"},
        )
    (volume, status), severity_counts, issue_counts = await asyncio.gather(
        volume_task,
        asyncio.gather(*severity_tasks),
        asyncio.gather(*issue_tasks),
    )
    return SuccessEnvelope(
        data={
            "week": selected,
            **weekly_metrics(volume, previous_volume, severity_counts, taxonomy_rows, issue_counts),
            "status": status,
            "taxonomy_status": taxonomy_status,
        },
        message="Weekly intelligence report.",
    )


@router.get("/breakdown")
async def breakdown(request: Request) -> SuccessEnvelope[dict[str, object]]:
    return SuccessEnvelope(data=await breakdown_data(request), message="Feedback breakdown.")
