"""Database tables: USER, CAMERA and VIOLATION (the ERD's SAFETY_EVENT, simplified for v0.1)."""
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.enums import CameraStatus, Role, ViolationStatus, ViolationType


def _in(column: str, enum_cls) -> str:
    values = ", ".join(f"'{e.value}'" for e in enum_cls)
    return f"{column} IN ({values})"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(_in("role", Role), name="role"),)

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Camera(Base):
    __tablename__ = "cameras"
    __table_args__ = (CheckConstraint(_in("status", CameraStatus), name="status"),)

    camera_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    label: Mapped[str] = mapped_column(String(100))
    location: Mapped[str] = mapped_column(String(200))
    # Stored only. v0.1 never connects to a stream.
    stream_url: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20), default=CameraStatus.active.value)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    violations: Mapped[list["Violation"]] = relationship(back_populates="camera")


class Violation(Base):
    __tablename__ = "violations"
    __table_args__ = (
        CheckConstraint(_in("violation_type", ViolationType), name="violation_type"),
        CheckConstraint(_in("status", ViolationStatus), name="status"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence_range"),
        # A violation is "new" if and only if nobody has reviewed it yet.
        CheckConstraint(
            "(status = 'new' AND reviewed_by IS NULL AND reviewed_at IS NULL) OR "
            "(status <> 'new' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)",
            name="review_consistency",
        ),
        Index("ix_violations_camera_id", "camera_id"),
        Index("ix_violations_status", "status"),
        Index("ix_violations_occurred_at", "occurred_at"),
    )

    violation_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    camera_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cameras.camera_id"))
    violation_type: Mapped[str] = mapped_column(String(30))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confidence: Mapped[float] = mapped_column(Float)
    evidence_ref: Mapped[str | None] = mapped_column(String(500))  # a reference only, no upload
    status: Mapped[str] = mapped_column(String(20), default=ViolationStatus.new.value)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.user_id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.user_id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)

    camera: Mapped[Camera] = relationship(back_populates="violations")
