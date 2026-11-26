"""Camera data only (no real stream is ever opened).

Admin: create / update.  Admin + supervisor: list / view.
"""
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_roles
from app.enums import Role
from app.errors import AppError
from app.models import Camera, User
from app.schemas import CameraCreate, CameraList, CameraRead, CameraUpdate

router = APIRouter(prefix="/cameras", tags=["cameras"])

admin_only = require_roles(Role.admin)
admin_or_supervisor = require_roles(Role.admin, Role.supervisor)


def _get_camera_or_404(db: Session, camera_id: uuid.UUID) -> Camera:
    camera = db.get(Camera, camera_id)
    if camera is None:
        raise AppError(404, "camera_not_found", "Camera not found.", details={"camera_id": str(camera_id)})
    return camera


@router.post("", response_model=CameraRead, status_code=status.HTTP_201_CREATED)
def create_camera(body: CameraCreate, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    camera = Camera(
        label=body.label,
        location=body.location,
        stream_url=body.stream_url,
        status=body.status.value,
    )
    db.add(camera)
    db.commit()
    db.refresh(camera)
    return camera


@router.get("", response_model=CameraList)
def list_cameras(db: Session = Depends(get_db), _: User = Depends(admin_or_supervisor)):
    cameras = db.scalars(select(Camera).order_by(Camera.created_at, Camera.label)).all()
    total = db.scalar(select(func.count()).select_from(Camera))
    return CameraList(items=cameras, total=total)


@router.get("/{camera_id}", response_model=CameraRead)
def get_camera(camera_id: uuid.UUID, db: Session = Depends(get_db), _: User = Depends(admin_or_supervisor)):
    return _get_camera_or_404(db, camera_id)


@router.patch("/{camera_id}", response_model=CameraRead)
def update_camera(
    camera_id: uuid.UUID,
    body: CameraUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(admin_only),
):
    camera = _get_camera_or_404(db, camera_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(camera, field, value.value if hasattr(value, "value") else value)
    db.commit()
    db.refresh(camera)
    return camera
