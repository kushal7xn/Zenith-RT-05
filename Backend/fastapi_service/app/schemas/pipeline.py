from datetime import datetime
from pydantic import BaseModel, Field


class FeedbackIngestRow(BaseModel):
    feedback_id: str = Field(min_length=1, max_length=255)
    channel: str | None = None
    created_at: datetime | None = None
    store_id: str | None = None
    rating: int | None = Field(default=None, ge=1, le=5)
    text: str | None = None
    clean_text: str | None = None
    issue_type_id: str = Field(min_length=1, max_length=64)
    issue_type: str | None = None
    department: str | None = None
    severity: str = Field(pattern="^(low|medium|high|critical)$")
    actionable: int = Field(ge=0, le=1)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    safety_flag: bool | None = None
    escalate: bool | None = None


class PipelineIngestPayload(BaseModel):
    records: list[FeedbackIngestRow] = Field(min_length=1, max_length=1000)
