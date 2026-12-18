from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MLPredictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=5000)

    @field_validator("text")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Text must contain at least one non-whitespace character.")
        return value


class MLReadiness(BaseModel):
    ready: bool
    missing_assets: list[str]


class MLPrediction(BaseModel):
    issue_type_id: str
    issue_type: str
    department: str
    severity: Literal["low", "medium", "high", "critical"]
    actionable: bool
    issue_confidence: float = Field(ge=0, le=1)
    severity_confidence: float = Field(ge=0, le=1)
    confidence: float = Field(ge=0, le=1)
    safety_flag: bool
    escalate: bool