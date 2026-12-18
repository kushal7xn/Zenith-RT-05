"""Private Supabase Storage helpers for feedback photos (`feedback-images` bucket)."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from app.core.config import Settings
from app.services.postgrest import read_headers

logger = logging.getLogger("fastapi_service.image_storage")

BUCKET = "feedback-images"
PREFIX = "items"
CACHE_TTL_SECONDS = 15.0
SIGNED_URL_EXPIRES_SECONDS = 3600

MIME_BY_EXT = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
}

_cache_ids: set[str] | None = None
_cache_until: float = 0.0


def reset_image_cache() -> None:
    global _cache_ids, _cache_until
    _cache_ids = None
    _cache_until = 0.0


def _storage_headers(settings: Settings, content_type: str | None = None) -> dict[str, str]:
    headers = read_headers(settings)
    if content_type:
        headers["Content-Type"] = content_type
    return headers


def object_path(feedback_id: str) -> str:
    return f"{PREFIX}/{feedback_id}"


async def upload_feedback_image(
    client: httpx.AsyncClient,
    settings: Settings,
    feedback_id: str,
    content: bytes,
    content_type: str,
) -> str | None:
    """Upload bytes to private Supabase Storage and return a signed URL."""
    key = settings.supabase_admin_key
    if key is None or not key.get_secret_value():
        return None
    path = object_path(feedback_id)
    headers = _storage_headers(settings, content_type)
    headers["x-upsert"] = "true"
    url = f"{settings.supabase_base_url}/storage/v1/object/{BUCKET}/{path}"
    response = await client.post(url, headers=headers, content=content)
    response.raise_for_status()
    global _cache_ids
    if _cache_ids is not None:
        _cache_ids.add(feedback_id)
    signed = await sign_feedback_images(client, settings, [feedback_id])
    return signed.get(feedback_id)


async def list_image_feedback_ids(
    client: httpx.AsyncClient,
    settings: Settings,
) -> set[str]:
    """Return cached feedback_ids that have a stored photo in Supabase Storage."""
    global _cache_ids, _cache_until
    now = time.monotonic()
    if _cache_ids is not None and now < _cache_until:
        return _cache_ids
    key = settings.supabase_admin_key
    if key is None or not key.get_secret_value():
        return set()
    try:
        found: set[str] = set()
        offset = 0
        limit = 1000
        while True:
            response = await client.post(
                f"{settings.supabase_base_url}/storage/v1/object/list/{BUCKET}",
                headers=_storage_headers(settings, "application/json"),
                json={"prefix": PREFIX, "limit": limit, "offset": offset},
            )
            if not response.is_success:
                return _cache_ids or set()
            batch = response.json()
            if not isinstance(batch, list):
                break
            for item in batch:
                name = item.get("name")
                if isinstance(name, str) and name.startswith("FB-"):
                    found.add(name)
            if len(batch) < limit:
                break
            offset += limit
        _cache_ids = found
        _cache_until = now + CACHE_TTL_SECONDS
        return found
    except (httpx.RequestError, ValueError):
        logger.debug("Could not list feedback images from Supabase Storage.")
        return _cache_ids or set()


async def sign_feedback_images(
    client: httpx.AsyncClient,
    settings: Settings,
    feedback_ids: list[str],
) -> dict[str, str]:
    """Batch-sign private Storage URLs for the given feedback IDs."""
    if not feedback_ids:
        return {}
    key = settings.supabase_admin_key
    if key is None or not key.get_secret_value():
        return {}
    unique_ids = list(dict.fromkeys(feedback_ids))
    paths = [object_path(fid) for fid in unique_ids]
    try:
        response = await client.post(
            f"{settings.supabase_base_url}/storage/v1/object/sign/{BUCKET}",
            headers=_storage_headers(settings, "application/json"),
            json={"paths": paths, "expiresIn": SIGNED_URL_EXPIRES_SECONDS},
        )
        if not response.is_success:
            return {}
        data = response.json()
        if not isinstance(data, list):
            return {}
        signed: dict[str, str] = {}
        base = settings.supabase_base_url
        for fid, entry in zip(unique_ids, data):
            if not isinstance(entry, dict) or entry.get("error"):
                continue
            rel = entry.get("signedURL") or entry.get("signedUrl")
            if isinstance(rel, str) and rel:
                if rel.startswith("http"):
                    signed[fid] = rel
                else:
                    suffix = rel if rel.startswith("/storage/v1/") else f"/storage/v1{rel}"
                    signed[fid] = f"{base}{suffix}"
        return signed
    except (httpx.RequestError, ValueError):
        logger.debug("Could not sign feedback image URLs.")
        return {}


async def attach_image_urls(
    client: httpx.AsyncClient,
    settings: Settings,
    rows: list[dict[str, Any]],
) -> None:
    """Attach `image_url` in place to feedback dicts that have a stored photo."""
    if not rows:
        return
    ids_present = await list_image_feedback_ids(client, settings)
    if not ids_present:
        return
    needed = [
        str(r["feedback_id"])
        for r in rows
        if r.get("feedback_id") and str(r["feedback_id"]) in ids_present
    ]
    if not needed:
        return
    signed = await sign_feedback_images(client, settings, needed)
    for row in rows:
        fid = str(row.get("feedback_id") or "")
        if fid in signed:
            row["image_url"] = signed[fid]
