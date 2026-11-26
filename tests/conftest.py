"""Test setup. Tests run against a REAL PostgreSQL database (aegix_test), created through
the Alembic migrations, so the migrations themselves are tested too."""
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

# These must be set BEFORE the app is imported (settings are read at import time).
TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://aegix:aegix_dev_password@localhost:5432/aegix_test",
)
os.environ["DATABASE_URL"] = TEST_DB_URL
os.environ["ENVIRONMENT"] = "test"
os.environ["SECRET_KEY"] = "test-only-secret-key-not-for-real-use-0123456789"

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.database import SessionLocal, engine  # noqa: E402
from app.enums import Role  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Camera, User  # noqa: E402
from app.security import hash_password  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PASSWORD = "Test-Password-123"


@pytest.fixture(scope="session", autouse=True)
def _database():
    # Safety: this suite wipes tables, so it must never point at the real database.
    assert engine.url.database.endswith("_test"), (
        f"Refusing to run: '{engine.url.database}' is not a *_test database."
    )
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def _clean_tables():
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE violations, cameras, users RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


def _make_user(role: Role, email: str) -> User:
    with SessionLocal() as s:
        user = User(full_name=f"Test {role.value}", email=email,
                    password_hash=hash_password(PASSWORD), role=role.value)
        s.add(user)
        s.commit()
        s.refresh(user)
        return user


def _login(client: TestClient, email: str) -> dict:
    r = client.post("/auth/login", data={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def admin(client):
    user = _make_user(Role.admin, "admin@aegix.test")
    return {"user": user, "headers": _login(client, user.email)}


@pytest.fixture
def supervisor(client):
    user = _make_user(Role.supervisor, "supervisor@aegix.test")
    return {"user": user, "headers": _login(client, user.email)}


@pytest.fixture
def worker(client):
    user = _make_user(Role.field_worker, "worker@aegix.test")
    return {"user": user, "headers": _login(client, user.email)}


@pytest.fixture
def camera(db) -> Camera:
    cam = Camera(label="Test Camera", location="Test location", status="active")
    db.add(cam)
    db.commit()
    db.refresh(cam)
    return cam


@pytest.fixture
def make_violation_payload(camera):
    def _make(**overrides) -> dict:
        payload = {
            "camera_id": str(camera.camera_id),
            "violation_type": "missing_ppe",
            "occurred_at": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat().replace("+00:00", "Z"),
            "confidence": 0.87,
            "evidence_ref": "evidence/test-001.jpg",
        }
        payload.update(overrides)
        return payload
    return _make


@pytest.fixture
def violation(client, supervisor, make_violation_payload) -> dict:
    r = client.post("/violations", json=make_violation_payload(), headers=supervisor["headers"])
    assert r.status_code == 201, r.text
    return r.json()


def random_uuid() -> str:
    return str(uuid.uuid4())
