"""Demo data: one admin, one supervisor, two cameras.

Run:  python -m app.seed
Safe to run many times (it only creates what is missing).
"""
from sqlalchemy import select

from app.config import get_settings
from app.database import SessionLocal
from app.enums import CameraStatus, Role
from app.models import Camera, User
from app.security import hash_password

SEED_CAMERAS = [
    {"label": "Gate A Camera", "location": "Main gate - entrance",
     "stream_url": "rtsp://camera-gate-a.local/stream"},
    {"label": "Assembly Line 1 Camera", "location": "Production hall - line 1",
     "stream_url": "rtsp://camera-line-1.local/stream"},
]


def run() -> None:
    s = get_settings()
    if not s.seed_admin_password or not s.seed_supervisor_password:
        raise SystemExit("Set SEED_ADMIN_PASSWORD and SEED_SUPERVISOR_PASSWORD in your .env first.")

    users = [
        (s.seed_admin_email, "AEGIX Admin", Role.admin, s.seed_admin_password),
        (s.seed_supervisor_email, "AEGIX Supervisor", Role.supervisor, s.seed_supervisor_password),
    ]
    with SessionLocal() as db:
        for email, full_name, role, password in users:
            email = email.lower()
            if db.scalar(select(User).where(User.email == email)) is None:
                db.add(User(full_name=full_name, email=email,
                            password_hash=hash_password(password), role=role.value))
                print(f"created user    {email} ({role.value})")
            else:
                print(f"exists  user    {email}")
        for cam in SEED_CAMERAS:
            if db.scalar(select(Camera).where(Camera.label == cam["label"])) is None:
                db.add(Camera(status=CameraStatus.active.value, **cam))
                print(f"created camera  {cam['label']}")
            else:
                print(f"exists  camera  {cam['label']}")
        db.commit()


if __name__ == "__main__":
    run()
