"""Image classification & private Supabase Storage upload routes for StorePulse."""

from __future__ import annotations

import logging
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, Response, UploadFile
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from app.api.dependencies import APIError, AuthenticatedUser, HttpClient, RequestSettings
from app.schemas.api import SuccessEnvelope
from app.services.image_storage import MIME_BY_EXT, upload_feedback_image
from app.services.postgrest import read_headers

logger = logging.getLogger("fastapi_service.image")

MAX_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_EXTENSIONS = set(MIME_BY_EXT.keys())
FEEDBACK_ID_RE = re.compile(r"^FB-[A-Za-z0-9_-]{1,64}$")


class ImageUploadLimit:
    """Reject excessive multipart image bodies before the form parser spools them."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "").rstrip("/")
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or not (
                path == "/api/v1/image/classify"
                or path.startswith("/api/v1/image/upload/")
            )
        ):
            return await self.app(scope, receive, send)
        limit = MAX_BYTES + 65536
        size = 0

        async def bounded_receive():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > limit:
                from starlette.formparsers import MultiPartException

                raise MultiPartException("Image upload too large.")
            return message

        async def bounded_send(message):
            if size <= limit:
                await send(message)

        await self.app(scope, bounded_receive, bounded_send)
        if size > limit:
            response = JSONResponse(
                {
                    "success": False,
                    "error": {
                        "code": "image_limit",
                        "message": "Image exceeds 10 MB.",
                    },
                },
                status_code=413,
            )
            await response(scope, receive, send)


def image_access(user: AuthenticatedUser, response: Response) -> None:
    if user.profile.role not in {"customer", "user", "staff", "manager", "admin"}:
        raise APIError(403, "forbidden", "Image access denied.")
    response.headers["Cache-Control"] = "private, no-store"


async def _read_and_validate_image(file: UploadFile) -> tuple[bytes, str, str]:
    filename = file.filename or ""
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise APIError(
            422,
            "invalid_image_type",
            "Upload a JPG, JPEG, PNG, WEBP, or BMP image.",
        )
    content = await file.read(MAX_BYTES + 1)
    await file.close()
    if not content:
        raise APIError(422, "empty_image", "The uploaded image file is empty.")
    if len(content) > MAX_BYTES:
        raise APIError(413, "image_limit", "Image exceeds 10 MB.")
    signatures = {
        ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff",
        ".png": b"\x89PNG\r\n\x1a\n", ".bmp": b"BM", ".webp": b"RIFF",
    }
    if not content.startswith(signatures[suffix]) or (suffix == ".webp" and content[8:12] != b"WEBP"):
        raise APIError(422, "invalid_image_type", "Image contents do not match the file extension.")
    return content, suffix, MIME_BY_EXT[suffix]


def _run_unified_predict(
    ai_dir: Path,
    *,
    image_path: str,
    text: str | None,
    metadata: dict[str, object],
) -> dict:
    root_str = str(ai_dir.parent.resolve())
    ai_str = str(ai_dir.resolve())
    for p in (root_str, ai_str):
        if p not in sys.path:
            sys.path.insert(0, p)

    from ai_engine.unified_predictor import predict_feedback

    return predict_feedback(
        text=text or None,
        image_path=image_path,
        metadata=metadata,
    )


router = APIRouter(
    prefix="/image",
    tags=["image"],
    dependencies=[Depends(image_access)],
)


@router.post("/classify")
async def classify_image(
    file: UploadFile,
    request: Request,
    text: Annotated[str, Form(max_length=5000)] = "",
    store_id: Annotated[str, Form(max_length=64)] = "",
    channel: Annotated[str, Form(max_length=64)] = "in_app",
) -> SuccessEnvelope[dict]:
    content, suffix, _ = await _read_and_validate_image(file)

    ai_dir: Path = request.app.state.settings.ml_engine_dir
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as handle:
            handle.write(content)
            tmp_path = handle.name

        metadata: dict[str, object] = {"channel": channel or "in_app"}
        if store_id.strip():
            metadata["store_id"] = store_id.strip()

        result = await run_in_threadpool(
            _run_unified_predict,
            ai_dir,
            image_path=tmp_path,
            text=text.strip() or None,
            metadata=metadata,
        )
    except APIError:
        raise
    except ImportError as error:
        logger.exception("Image classification dependencies are missing.")
        raise APIError(
            503,
            "image_ml_unavailable",
            "Image classification runtime is not installed.",
        ) from error
    except Exception as error:
        logger.exception("Image classification failed (%s).", type(error).__name__)
        raise APIError(
            503,
            "image_ml_unavailable",
            "Could not classify the image right now. Try again shortly.",
        ) from error
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    if not result.get("success", False):
        err = result.get("error") or {}
        code = str(err.get("code") or "image_classification_failed")
        message = str(err.get("message") or "Image could not be classified.")
        status = 422 if "invalid" in code or "unsupported" in code or "corrupt" in code else 503
        raise APIError(status, code, message)

    return SuccessEnvelope(
        data=result,
        message="Image classified.",
    )


@router.post("/upload/{feedback_id}", status_code=201)
async def upload_image(
    feedback_id: str,
    file: UploadFile,
    user: AuthenticatedUser,
    client: HttpClient,
    settings: RequestSettings,
) -> SuccessEnvelope[dict]:
    if not FEEDBACK_ID_RE.match(feedback_id):
        raise APIError(422, "invalid_feedback_id", "Invalid feedback ID.")

    content, _, content_type = await _read_and_validate_image(file)

    # Verify the feedback exists and the caller is either its submitter or staff/manager/admin.
    params: dict[str, str] = {
        "feedback_id": f"eq.{feedback_id}",
        "select": "feedback_id,store_id,submitted_by",
        "limit": "1",
    }
    res = await client.get(
        f"{settings.supabase_base_url}/rest/v1/issue_resolutions",
        headers=read_headers(settings),
        params=params,
    )
    if not res.is_success:
        raise APIError(503, "storage_unavailable", "Could not verify feedback record.")
    rows = res.json()
    if not rows:
        raise APIError(404, "not_found", "Feedback record not found.")
    row = rows[0]
    role = user.profile.role
    if role in ("customer", "user") and str(row.get("submitted_by")) != str(user.user_id):
        raise APIError(403, "forbidden", "You can only attach photos to your own feedback.")
    if role in ("staff", "manager") and row.get("store_id") != user.profile.store_id:
        raise APIError(403, "forbidden", "You can only attach photos for your assigned store.")

    try:
        signed_url = await upload_feedback_image(
            client, settings, feedback_id, content, content_type
        )
    except Exception as error:
        logger.exception("Supabase image upload failed (%s).", type(error).__name__)
        raise APIError(
            503,
            "storage_unavailable",
            "Could not save the image to Supabase Storage.",
        ) from error

    return SuccessEnvelope(
        data={"feedback_id": feedback_id, "image_url": signed_url},
        message="Photo saved.",
    )
