from typing import Annotated

from fastapi import APIRouter, Depends, Form, Response, UploadFile
from starlette.responses import JSONResponse
from pydantic import Field

from app.api.dependencies import APIError, AuthenticatedUser, HttpClient, RequestSettings
from app.schemas.api import SuccessEnvelope
from app.schemas.workflow import StrictInput
from app.services.voice_service import MAX_BYTES, VoiceService


class VoiceUploadLimit:
    """Reject excessive multipart bodies before the form parser spools them."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (scope["type"] != "http" or scope["method"] != "POST"
                or scope["path"].rstrip("/") != "/api/v1/voice/transcribe-and-translate"):
            return await self.app(scope, receive, send)
        # Allow a small multipart envelope in addition to the exact file limit.
        limit = MAX_BYTES + 65536
        size = 0

        async def bounded_receive():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > limit:
                from starlette.formparsers import MultiPartException
                raise MultiPartException("Audio upload too large.")
            return message

        async def bounded_send(message):
            if size <= limit:
                await send(message)

        await self.app(scope, bounded_receive, bounded_send)
        if size > limit:
            response = JSONResponse({"success":False, "error":{"code":"audio_limit",
                "message":"Recording exceeds 10 MB."}}, status_code=413)
            await response(scope, receive, send)


def voice_access(user: AuthenticatedUser, response: Response):
    if user.profile.role not in {"customer", "user", "staff", "manager", "admin"}:
        raise APIError(403, "forbidden", "Voice access denied.")
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/voice", tags=["voice"], dependencies=[Depends(voice_access)])
SOURCE = r"^(auto|[a-z]{2,3})$"
TARGET = r"^[a-z]{2,3}$"


class Translation(StrictInput):
    text: str = Field(min_length=1, max_length=5000)
    source_language: str = Field(default="auto", pattern=SOURCE)
    target_language: str = Field(default="en", pattern=TARGET)


@router.post("/transcribe-and-translate")
async def transcribe(file: UploadFile, client: HttpClient, settings: RequestSettings,
                     source_language: Annotated[str, Form(pattern=SOURCE)] = "auto",
                     target_language: Annotated[str, Form(pattern=TARGET)] = "en") -> SuccessEnvelope[dict]:
    data = await VoiceService(client, settings).transcribe(file, source_language, target_language)
    return SuccessEnvelope(data=data, message="Review the transcript before submitting.")


@router.post("/translate-text")
async def translate(body: Translation, client: HttpClient, settings: RequestSettings) -> SuccessEnvelope[dict]:
    data = await VoiceService(client, settings).translate(body.text, body.source_language, body.target_language)
    return SuccessEnvelope(data=data, message="Translation ready.")

