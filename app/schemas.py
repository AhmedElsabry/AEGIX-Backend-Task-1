"""Request / response models (Pydantic). This file is the API contract."""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.enums import CameraStatus, ReviewDecision, Role, ViolationStatus, ViolationType

ALLOWED_STREAM_SCHEMES = ("rtsp://", "rtmp://", "http://", "https://")
FUTURE_TOLERANCE = timedelta(seconds=60)  # allowed clock difference between sender and server


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are rejected, not ignored


# ---------- auth ----------
class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    user_id: uuid.UUID
    full_name: str
    email: str
    role: Role


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Seconds until the token expires")
    user: UserRead


# ---------- cameras ----------
def _check_stream_url(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value.lower().startswith(ALLOWED_STREAM_SCHEMES):
        raise ValueError("stream_url must start with rtsp://, rtmp://, http:// or https://")
    return value


class CameraCreate(StrictModel):
    label: str = Field(min_length=1, max_length=100)
    location: str = Field(min_length=1, max_length=200)
    stream_url: str | None = Field(default=None, max_length=500)
    status: CameraStatus = CameraStatus.active

    @field_validator("label", "location")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v

    _stream = field_validator("stream_url")(_check_stream_url)


class CameraUpdate(StrictModel):
    """PATCH body: send only the fields you want to change."""
    label: str | None = Field(default=None, min_length=1, max_length=100)
    location: str | None = Field(default=None, min_length=1, max_length=200)
    stream_url: str | None = Field(default=None, max_length=500)  # null clears it
    status: CameraStatus | None = None

    @field_validator("label", "location", "status")
    @classmethod
    def _not_null(cls, v: Any) -> Any:
        if v is None:
            raise ValueError("must not be null")
        return v

    @field_validator("label", "location")
    @classmethod
    def _strip_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v

    _stream = field_validator("stream_url")(_check_stream_url)

    @model_validator(mode="after")
    def _at_least_one(self) -> "CameraUpdate":
        if not self.model_fields_set:
            raise ValueError("send at least one field to update")
        return self


class CameraRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    camera_id: uuid.UUID
    label: str
    location: str
    stream_url: str | None
    status: CameraStatus
    created_at: datetime
    updated_at: datetime


class CameraList(BaseModel):
    items: list[CameraRead]
    total: int


# ---------- violations ----------
class ViolationCreate(StrictModel):
    camera_id: uuid.UUID
    violation_type: ViolationType
    occurred_at: datetime = Field(
        description="ISO 8601 with timezone, e.g. 2026-11-24T10:30:00Z. Must not be in the future."
    )
    confidence: float = Field(ge=0.0, le=1.0, allow_inf_nan=False, description="0.0 to 1.0 inclusive")
    evidence_ref: str | None = Field(default=None, min_length=1, max_length=500)

    @field_validator("occurred_at", mode="before")
    @classmethod
    def _must_be_iso_string(cls, v: Any) -> Any:
        if not isinstance(v, str):
            raise ValueError("occurred_at must be an ISO 8601 string, e.g. 2026-11-24T10:30:00Z")
        return v

    @field_validator("occurred_at")
    @classmethod
    def _aware_utc_not_future(cls, v: datetime) -> datetime:
        if v.tzinfo is None or v.utcoffset() is None:
            raise ValueError("occurred_at must include a timezone, e.g. 2026-11-24T10:30:00Z")
        v = v.astimezone(timezone.utc)
        if v > datetime.now(timezone.utc) + FUTURE_TOLERANCE:
            raise ValueError("occurred_at must not be in the future")
        return v


class ViolationStatusUpdate(StrictModel):
    status: ReviewDecision
    note: str | None = Field(default=None, min_length=1, max_length=500)


class ViolationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    violation_id: uuid.UUID
    camera_id: uuid.UUID
    violation_type: ViolationType
    occurred_at: datetime
    confidence: float
    evidence_ref: str | None
    status: ViolationStatus
    created_by: uuid.UUID | None
    created_at: datetime
    reviewed_by: uuid.UUID | None
    reviewed_at: datetime | None
    review_note: str | None


class ViolationPage(BaseModel):
    items: list[ViolationRead]
    total: int
    page: int
    page_size: int
    pages: int
