from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Violation
from tests.conftest import random_uuid


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


# ---------------- the main path (what the demo shows) ----------------
def test_main_flow_create_list_view_confirm_and_persist(client, supervisor, camera, make_violation_payload):
    h = supervisor["headers"]

    # 1. submit
    created = client.post("/violations", json=make_violation_payload(), headers=h)
    assert created.status_code == 201
    v = created.json()
    assert v["status"] == "new"
    assert v["reviewed_by"] is None and v["reviewed_at"] is None
    assert v["created_by"] == str(supervisor["user"].user_id)
    vid = v["violation_id"]

    # 2. list
    listed = client.get("/violations", headers=h).json()
    assert listed["total"] == 1
    assert listed["items"][0]["violation_id"] == vid

    # 3. view
    detail = client.get(f"/violations/{vid}", headers=h)
    assert detail.status_code == 200
    assert detail.json()["confidence"] == 0.87

    # 4. confirm
    reviewed = client.patch(f"/violations/{vid}/status", json={"status": "confirmed", "note": "Checked on site"}, headers=h)
    assert reviewed.status_code == 200
    r = reviewed.json()
    assert r["status"] == "confirmed"
    assert r["reviewed_by"] == str(supervisor["user"].user_id)
    assert r["reviewed_at"] is not None
    assert r["review_note"] == "Checked on site"

    # 5. the change really is in the database (read through a brand-new session)
    with SessionLocal() as fresh:
        row = fresh.scalar(select(Violation).where(Violation.violation_id == r["violation_id"]))
        assert row.status == "confirmed"
        assert str(row.reviewed_by) == str(supervisor["user"].user_id)
        assert row.reviewed_at is not None


def test_false_alarm_decision(client, supervisor, violation):
    r = client.patch(f"/violations/{violation['violation_id']}/status",
                     json={"status": "false_alarm"}, headers=supervisor["headers"])
    assert r.status_code == 200
    assert r.json()["status"] == "false_alarm"


def test_admin_can_also_submit_and_review(client, admin, make_violation_payload):
    created = client.post("/violations", json=make_violation_payload(), headers=admin["headers"])
    assert created.status_code == 201
    vid = created.json()["violation_id"]
    r = client.patch(f"/violations/{vid}/status", json={"status": "confirmed"}, headers=admin["headers"])
    assert r.status_code == 200


def test_all_agreed_violation_types_are_accepted(client, supervisor, make_violation_payload):
    for t in ("missing_ppe", "zone_entry", "fall_indicator"):
        r = client.post("/violations", json=make_violation_payload(violation_type=t), headers=supervisor["headers"])
        assert r.status_code == 201, t


def test_evidence_ref_is_optional(client, supervisor, make_violation_payload):
    payload = make_violation_payload()
    del payload["evidence_ref"]
    r = client.post("/violations", json=payload, headers=supervisor["headers"])
    assert r.status_code == 201
    assert r.json()["evidence_ref"] is None


def test_confidence_boundaries_are_inclusive(client, supervisor, make_violation_payload):
    for c in (0, 0.0, 1, 1.0):
        r = client.post("/violations", json=make_violation_payload(confidence=c), headers=supervisor["headers"])
        assert r.status_code == 201, c


def test_timestamp_with_offset_is_stored_as_utc(client, supervisor, make_violation_payload):
    r = client.post("/violations", json=make_violation_payload(
        occurred_at=iso(datetime.now(timezone.utc) - timedelta(hours=2)).replace("Z", "+00:00")),
        headers=supervisor["headers"])
    assert r.status_code == 201
    r2 = client.post("/violations", json=make_violation_payload(occurred_at="2026-11-24T12:30:00+02:00"),
                     headers=supervisor["headers"])
    assert r2.status_code == 201
    assert r2.json()["occurred_at"].startswith("2026-11-24T10:30:00")


# ---------------- validation (bad data) ----------------
@pytest.mark.parametrize("overrides", [
    {"confidence": -0.01},
    {"confidence": 1.01},
    {"confidence": 87},
    {"confidence": "high"},
    {"confidence": None},
    {"violation_type": "no_helmet"},
    {"violation_type": "MISSING_PPE"},
    {"violation_type": ""},
    {"occurred_at": "2026-11-24T10:30:00"},          # no timezone
    {"occurred_at": "yesterday"},
    {"occurred_at": 1764000000},                      # unix number, not ISO string
    {"occurred_at": None},
    {"camera_id": "not-a-uuid"},
    {"camera_id": None},
    {"evidence_ref": ""},
    {"evidence_ref": "x" * 501},
    {"status": "confirmed"},                          # status cannot be set on creation
    {"unknown_field": 1},
])
def test_invalid_violation_payload_is_422(client, supervisor, make_violation_payload, overrides):
    r = client.post("/violations", json=make_violation_payload(**overrides), headers=supervisor["headers"])
    assert r.status_code == 422, overrides
    err = r.json()["error"]
    assert err["code"] == "validation_error"
    assert err["details"] and "field" in err["details"][0]


def test_confidence_nan_is_rejected(client, supervisor, make_violation_payload):
    body = '{"camera_id": "%s", "violation_type": "missing_ppe", "occurred_at": "%s", "confidence": NaN}' % (
        make_violation_payload()["camera_id"], iso(datetime.now(timezone.utc) - timedelta(minutes=1)))
    r = client.post("/violations", content=body,
                    headers={**supervisor["headers"], "content-type": "application/json"})
    assert r.status_code == 422


def test_missing_required_fields_lists_each_one(client, supervisor):
    r = client.post("/violations", json={}, headers=supervisor["headers"])
    assert r.status_code == 422
    fields = {d["field"] for d in r.json()["error"]["details"]}
    assert {"camera_id", "violation_type", "occurred_at", "confidence"} <= fields


def test_future_timestamp_is_rejected(client, supervisor, make_violation_payload):
    future = iso(datetime.now(timezone.utc) + timedelta(hours=1))
    r = client.post("/violations", json=make_violation_payload(occurred_at=future), headers=supervisor["headers"])
    assert r.status_code == 422
    assert "future" in r.json()["error"]["details"][0]["message"]


def test_malformed_json_body_is_422_in_standard_format(client, supervisor):
    r = client.post("/violations", content="{not json", headers={**supervisor["headers"], "content-type": "application/json"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_unknown_camera_is_404_and_nothing_is_saved(client, supervisor, make_violation_payload, db):
    r = client.post("/violations", json=make_violation_payload(camera_id=random_uuid()), headers=supervisor["headers"])
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "camera_not_found"
    assert db.scalar(select(Violation)) is None


# ---------------- list: pagination + filters ----------------
@pytest.fixture
def many(client, supervisor, camera, db, make_violation_payload):
    """5 violations on `camera`, 2 on a second camera; two of them reviewed."""
    from app.models import Camera
    other = Camera(label="Other", location="Elsewhere", status="active")
    db.add(other)
    db.commit()
    db.refresh(other)
    base = datetime.now(timezone.utc) - timedelta(hours=1)
    ids = []
    for i in range(5):
        r = client.post("/violations", json=make_violation_payload(occurred_at=iso(base + timedelta(minutes=i))),
                        headers=supervisor["headers"])
        ids.append(r.json()["violation_id"])
    for i in range(2):
        client.post("/violations", json=make_violation_payload(
            camera_id=str(other.camera_id), violation_type="zone_entry", occurred_at=iso(base + timedelta(minutes=10 + i))),
            headers=supervisor["headers"])
    client.patch(f"/violations/{ids[0]}/status", json={"status": "confirmed"}, headers=supervisor["headers"])
    client.patch(f"/violations/{ids[1]}/status", json={"status": "false_alarm"}, headers=supervisor["headers"])
    return {"camera": camera, "other": other, "ids": ids}


def test_pagination(client, supervisor, many):
    h = supervisor["headers"]
    p1 = client.get("/violations?page=1&page_size=3", headers=h).json()
    p2 = client.get("/violations?page=2&page_size=3", headers=h).json()
    p3 = client.get("/violations?page=3&page_size=3", headers=h).json()
    assert (p1["total"], p1["pages"], p1["page"], p1["page_size"]) == (7, 3, 1, 3)
    assert [len(p["items"]) for p in (p1, p2, p3)] == [3, 3, 1]
    seen = [i["violation_id"] for p in (p1, p2, p3) for i in p["items"]]
    assert len(set(seen)) == 7  # no duplicates, nothing missing across pages


def test_list_is_newest_first(client, supervisor, many):
    items = client.get("/violations", headers=supervisor["headers"]).json()["items"]
    times = [i["occurred_at"] for i in items]
    assert times == sorted(times, reverse=True)


def test_page_beyond_the_end_is_empty_not_an_error(client, supervisor, many):
    r = client.get("/violations?page=99&page_size=10", headers=supervisor["headers"])
    assert r.status_code == 200
    assert r.json()["items"] == [] and r.json()["total"] == 7


def test_filter_by_camera(client, supervisor, many):
    r = client.get(f"/violations?camera_id={many['other'].camera_id}", headers=supervisor["headers"]).json()
    assert r["total"] == 2
    assert all(i["camera_id"] == str(many["other"].camera_id) for i in r["items"])


def test_filter_by_status(client, supervisor, many):
    h = supervisor["headers"]
    assert client.get("/violations?status=new", headers=h).json()["total"] == 5
    assert client.get("/violations?status=confirmed", headers=h).json()["total"] == 1
    assert client.get("/violations?status=false_alarm", headers=h).json()["total"] == 1


def test_filters_combine(client, supervisor, many):
    r = client.get(f"/violations?camera_id={many['camera'].camera_id}&status=new&violation_type=missing_ppe",
                   headers=supervisor["headers"]).json()
    assert r["total"] == 3


@pytest.mark.parametrize("query", [
    "page=0", "page=-1", "page=abc", "page_size=0", "page_size=101", "page_size=x",
    "status=done", "violation_type=nope", "camera_id=123",
])
def test_invalid_query_params_are_422(client, supervisor, query):
    r = client.get(f"/violations?{query}", headers=supervisor["headers"])
    assert r.status_code == 422, query
    assert r.json()["error"]["code"] == "validation_error"


# ---------------- view ----------------
def test_view_unknown_violation_is_404(client, supervisor):
    r = client.get(f"/violations/{random_uuid()}", headers=supervisor["headers"])
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "violation_not_found"


def test_view_malformed_violation_id_is_422(client, supervisor):
    assert client.get("/violations/123", headers=supervisor["headers"]).status_code == 422


# ---------------- review (PATCH status) ----------------
@pytest.mark.parametrize("bad", [{"status": "new"}, {"status": "closed"}, {"status": ""}, {}, {"status": None},
                                 {"status": "confirmed", "extra": 1}])
def test_invalid_review_body_is_422(client, supervisor, violation, bad):
    r = client.patch(f"/violations/{violation['violation_id']}/status", json=bad, headers=supervisor["headers"])
    assert r.status_code == 422, bad
    # and the violation did not change
    again = client.get(f"/violations/{violation['violation_id']}", headers=supervisor["headers"]).json()
    assert again["status"] == "new"


def test_reviewing_twice_is_409_and_keeps_first_decision(client, supervisor, violation):
    url = f"/violations/{violation['violation_id']}/status"
    assert client.patch(url, json={"status": "confirmed"}, headers=supervisor["headers"]).status_code == 200
    second = client.patch(url, json={"status": "false_alarm"}, headers=supervisor["headers"])
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "invalid_status_transition"
    final = client.get(f"/violations/{violation['violation_id']}", headers=supervisor["headers"]).json()
    assert final["status"] == "confirmed"


def test_review_unknown_violation_is_404(client, supervisor):
    r = client.patch(f"/violations/{random_uuid()}/status", json={"status": "confirmed"}, headers=supervisor["headers"])
    assert r.status_code == 404


# ---------------- permissions ----------------
def test_every_violation_endpoint_requires_a_token(client, violation):
    vid = violation["violation_id"]
    calls = [
        client.post("/violations", json={}),
        client.get("/violations"),
        client.get(f"/violations/{vid}"),
        client.patch(f"/violations/{vid}/status", json={"status": "confirmed"}),
    ]
    for r in calls:
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "not_authenticated"


def test_field_worker_is_forbidden_everywhere(client, worker, violation, make_violation_payload):
    vid = violation["violation_id"]
    h = worker["headers"]
    assert client.post("/violations", json=make_violation_payload(), headers=h).status_code == 403
    assert client.get("/violations", headers=h).status_code == 403
    assert client.get(f"/violations/{vid}", headers=h).status_code == 403
    assert client.patch(f"/violations/{vid}/status", json={"status": "confirmed"}, headers=h).status_code == 403
    # still untouched
    with SessionLocal() as s:
        assert s.scalar(select(Violation.status).where(Violation.violation_id == vid)) == "new"


def test_forbidden_response_does_not_validate_body_first(client, worker):
    """A forbidden caller gets 403 even with an invalid body (permission is checked first)."""
    r = client.post("/violations", json={}, headers=worker["headers"])
    assert r.status_code == 403


# ---------------- error format & misc ----------------
def test_unknown_route_uses_standard_error_format(client):
    r = client.get("/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_database_rejects_inconsistent_review_state(db, violation):
    """The DB itself refuses a 'confirmed' row with no reviewer (second line of defence)."""
    from sqlalchemy.exc import IntegrityError
    row = db.scalar(select(Violation).where(Violation.violation_id == violation["violation_id"]))
    row.status = "confirmed"
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_two_reviewers_at_the_same_moment_only_one_wins(client, supervisor, admin, violation):
    """Two simultaneous reviews of the same violation: exactly one gets 200, the other 409.
    This relies on the row lock (SELECT ... FOR UPDATE) in review_violation."""
    from concurrent.futures import ThreadPoolExecutor

    from fastapi.testclient import TestClient

    from app.main import app

    url = f"/violations/{violation['violation_id']}/status"

    def review(headers, decision):
        with TestClient(app) as c:
            return c.patch(url, json={"status": decision}, headers=headers).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(review, supervisor["headers"], "confirmed")
        second = pool.submit(review, admin["headers"], "false_alarm")
        codes = sorted([first.result(), second.result()])
    assert codes == [200, 409]
    with SessionLocal() as s:
        assert s.scalar(select(Violation.status).where(Violation.violation_id == violation["violation_id"])) != "new"
