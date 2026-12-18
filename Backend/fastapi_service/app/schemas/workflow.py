from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Status = Literal["open", "in_progress", "pending_verification", "solved", "reopened"]


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


VOICE_FIELDS = ("input_mode", "source_language", "original_transcript", "translated_text")


class VoiceInput(StrictInput):
    input_mode: Literal["text", "voice"] = "text"
    source_language: str | None = Field(None, pattern=r"^([a-z]{2,3}|auto)$")
    original_transcript: str | None = Field(None, max_length=5000)
    translated_text: str | None = Field(None, max_length=5000)

    def metadata(self):
        return {key: getattr(self, key) for key in VOICE_FIELDS}

    @model_validator(mode="after")
    def validate_voice(self):
        if self.input_mode == "voice":
            if not (self.original_transcript and self.translated_text and self.source_language):
                raise ValueError("Review the original and English transcripts first.")
        elif any((self.original_transcript, self.translated_text, self.source_language)):
            raise ValueError("Transcript fields require voice mode.")
        return self


class Submission(VoiceInput):
    store_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    channel: Literal["online_review", "in_app", "call_centre_ticket", "staff_shift_note"]
    feedback_text: str = Field(min_length=1, max_length=5000)


    @model_validator(mode="after")
    def english_feedback(self):
        if self.translated_text and self.feedback_text != self.translated_text:
            raise ValueError("Submit the reviewed English text.")
        return self


class StaffUpdate(VoiceInput):
    status: Literal["in_progress", "pending_verification"]
    staff_note: str | None = Field(None, max_length=2000)

    @model_validator(mode="after")
    def require_resolution_note(self):
        if self.translated_text and self.translated_text != self.staff_note:
            raise ValueError("Submit the reviewed English note.")
        if self.status == "pending_verification" and not self.staff_note:
            raise ValueError("A resolution note is required.")
        return self


class Verification(StrictInput):
    status: Literal["solved", "reopened"]
    manager_note: str | None = Field(None, max_length=2000)

