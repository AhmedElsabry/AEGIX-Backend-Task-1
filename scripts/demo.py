"""End-to-end demo of the main path, with proof that the change is saved in the database.

    login -> submit violation -> list it -> view it -> confirm it -> read it back FROM THE DATABASE

Requirements: the API is running (uvicorn), the DB is migrated and seeded.
Run:   python -m scripts.demo            (optional: API_URL=http://127.0.0.1:8000)
"""
import os
import sys
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import create_engine, text

from app.config import get_settings

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000").rstrip("/")
settings = get_settings()
failures = 0


def step(title: str) -> None:
    print(f"\n=== {title}")


def check(condition: bool, message: str) -> None:
    global failures
    print(f"  [{'OK' if condition else 'FAIL'}] {message}")
    if not condition:
        failures += 1


def main() -> int:
    client = httpx.Client(base_url=API_URL, timeout=10)

    step("0. API is up")
    try:
        check(client.get("/health").json() == {"status": "ok"}, f"GET {API_URL}/health -> ok")
    except httpx.HTTPError as exc:
        print(f"  Cannot reach the API at {API_URL}: {exc}\n  Start it first: uvicorn app.main:app")
        return 1

    step("1. Login as supervisor")
    r = client.post("/auth/login", data={"username": settings.seed_supervisor_email,
                                         "password": settings.seed_supervisor_password})
    check(r.status_code == 200, f"POST /auth/login -> {r.status_code}")
    if r.status_code != 200:
        print("  Did you run `python -m app.seed`?")
        return 1
    token = r.json()["access_token"]
    me = r.json()["user"]
    headers = {"Authorization": f"Bearer {token}"}
    print(f"  logged in as {me['email']} (role: {me['role']})")

    step("1b. Without a token the API refuses")
    check(client.get("/violations").status_code == 401, "GET /violations without token -> 401")

    step("2. Pick a seeded camera")
    cameras = client.get("/cameras", headers=headers).json()["items"]
    check(len(cameras) >= 1, f"{len(cameras)} cameras available")
    camera = cameras[0]
    print(f"  using camera '{camera['label']}' ({camera['camera_id']})")

    step("3. Submit a test violation")
    occurred = (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat().replace("+00:00", "Z")
    payload = {"camera_id": camera["camera_id"], "violation_type": "missing_ppe",
               "occurred_at": occurred, "confidence": 0.91, "evidence_ref": "evidence/demo-001.jpg"}
    r = client.post("/violations", json=payload, headers=headers)
    check(r.status_code == 201, f"POST /violations -> {r.status_code}")
    violation = r.json()
    vid = violation["violation_id"]
    check(violation["status"] == "new", f"new violation {vid} has status 'new'")

    step("4. List violations (filter: this camera, status=new)")
    r = client.get("/violations", params={"camera_id": camera["camera_id"], "status": "new"}, headers=headers)
    check(r.status_code == 200, f"GET /violations -> {r.status_code}, total={r.json()['total']}")
    check(vid in [v["violation_id"] for v in r.json()["items"]], "our violation is in the list")

    step("5. View the details")
    r = client.get(f"/violations/{vid}", headers=headers)
    check(r.status_code == 200 and r.json()["confidence"] == 0.91, "GET /violations/{id} -> details match")

    step("6. Confirm it (new -> confirmed)")
    r = client.patch(f"/violations/{vid}/status", headers=headers,
                     json={"status": "confirmed", "note": "Confirmed in demo"})
    check(r.status_code == 200, f"PATCH /violations/{{id}}/status -> {r.status_code}")
    check(r.json()["status"] == "confirmed", "response says status = confirmed")

    step("7. PROOF: read the row straight from PostgreSQL (not through the API)")
    engine = create_engine(settings.database_url)
    with engine.connect() as conn:
        row = conn.execute(text(
            "SELECT v.status, v.confidence, v.reviewed_at, u.email AS reviewer "
            "FROM violations v LEFT JOIN users u ON u.user_id = v.reviewed_by "
            "WHERE v.violation_id = :id"), {"id": vid}).mappings().one()
    print(f"  DB row -> status={row['status']}, reviewed_by={row['reviewer']}, reviewed_at={row['reviewed_at']}")
    check(row["status"] == "confirmed", "database status = confirmed")
    check(row["reviewer"] == me["email"], "database reviewed_by = the supervisor")
    check(row["reviewed_at"] is not None, "database reviewed_at is set")

    step("8. A decision cannot be changed afterwards")
    r = client.patch(f"/violations/{vid}/status", json={"status": "false_alarm"}, headers=headers)
    check(r.status_code == 409, f"second review -> {r.status_code} ({r.json()['error']['code']})")

    print("\n" + ("DEMO PASSED: all checks OK" if failures == 0 else f"DEMO FAILED: {failures} check(s) failed"))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
