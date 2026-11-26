"""Violations: submit, list, view, review.

Admin + supervisor can use every endpoint here. Field workers and anonymous callers cannot.
"""
import math
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_roles
from app.enums import Role, ViolationStatus, ViolationType
from app.errors import AppError
from app.models import Camera, User, Violation
from app.schemas import ViolationCreate, ViolationPage, ViolationRead, ViolationStatusUpdate

router = APIRouter(prefix="/violations", tags=["violations"])

admin_or_supervisor = require_roles(Role.admin, Role.supervisor)


@router.post("", response_model=ViolationRead, status_code=status.HTTP_201_CREATED)
def create_violation(
    body: ViolationCreate,
    db: Session = Depends(get_db),
    user: User = Depends(admin_or_supervisor),
):
    if db.get(Camera, body.camera_id) is None:
        raise AppError(404, "camera_not_found", "The camera does not exist.",
                       details={"camera_id": str(body.camera_id)})
    violation = Violation(
        camera_id=body.camera_id,
        violation_type=body.violation_type.value,
        occurred_at=body.occurred_at,
        confidence=body.confidence,
        evidence_ref=body.evidence_ref,
        status=ViolationStatus.new.value,
        created_by=user.user_id,
    )
    db.add(violation)
    db.commit()
    db.refresh(violation)
    return violation


@router.get("", response_model=ViolationPage)
def list_violations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    camera_id: uuid.UUID | None = None,
    status: ViolationStatus | None = None,
    violation_type: ViolationType | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(admin_or_supervisor),
):
    """Newest first (by `occurred_at`). Filters can be combined."""
    conditions = []
    if camera_id is not None:
        conditions.append(Violation.camera_id == camera_id)
    if status is not None:
        conditions.append(Violation.status == status.value)
    if violation_type is not None:
        conditions.append(Violation.violation_type == violation_type.value)

    total = db.scalar(select(func.count()).select_from(Violation).where(*conditions))
    items = db.scalars(
        select(Violation)
        .where(*conditions)
        .order_by(Violation.occurred_at.desc(), Violation.violation_id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return ViolationPage(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{violation_id}", response_model=ViolationRead)
def get_violation(violation_id: uuid.UUID, db: Session = Depends(get_db), _: User = Depends(admin_or_supervisor)):
    violation = db.get(Violation, violation_id)
    if violation is None:
        raise AppError(404, "violation_not_found", "Violation not found.",
                       details={"violation_id": str(violation_id)})
    return violation


@router.patch("/{violation_id}/status", response_model=ViolationRead)
def review_violation(
    violation_id: uuid.UUID,
    body: ViolationStatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(admin_or_supervisor),
):
    """Review a violation: `new` -> `confirmed` or `false_alarm`. A decision is final in v0.1."""
    # FOR UPDATE: if two supervisors review at the same moment, the second waits,
    # then sees the first decision and gets a clean 409 instead of overwriting it.
    violation = db.scalar(select(Violation).where(Violation.violation_id == violation_id).with_for_update())
    if violation is None:
        raise AppError(404, "violation_not_found", "Violation not found.",
                       details={"violation_id": str(violation_id)})
    if violation.status != ViolationStatus.new.value:
        raise AppError(
            409,
            "invalid_status_transition",
            f"Only a 'new' violation can be reviewed; this one is already '{violation.status}'.",
            details={"current_status": violation.status, "requested_status": body.status.value},
        )
    violation.status = body.status.value
    violation.reviewed_by = user.user_id
    violation.reviewed_at = datetime.now(timezone.utc)
    violation.review_note = body.note
    db.commit()
    db.refresh(violation)
    return violation
