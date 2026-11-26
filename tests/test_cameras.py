from tests.conftest import random_uuid

NEW_CAMERA = {"label": "Gate B", "location": "Warehouse gate", "stream_url": "rtsp://gate-b.local/stream"}


def test_admin_can_create_camera(client, admin):
    r = client.post("/cameras", json=NEW_CAMERA, headers=admin["headers"])
    assert r.status_code == 201
    body = r.json()
    assert body["label"] == "Gate B"
    assert body["status"] == "active"  # default
    assert body["camera_id"]


def test_supervisor_cannot_create_camera(client, supervisor):
    r = client.post("/cameras", json=NEW_CAMERA, headers=supervisor["headers"])
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "forbidden"


def test_field_worker_cannot_use_cameras_at_all(client, worker, camera):
    assert client.get("/cameras", headers=worker["headers"]).status_code == 403
    assert client.get(f"/cameras/{camera.camera_id}", headers=worker["headers"]).status_code == 403


def test_camera_endpoints_require_token(client, camera):
    assert client.post("/cameras", json=NEW_CAMERA).status_code == 401
    assert client.get("/cameras").status_code == 401
    assert client.get(f"/cameras/{camera.camera_id}").status_code == 401
    assert client.patch(f"/cameras/{camera.camera_id}", json={"label": "x"}).status_code == 401


def test_supervisor_can_list_and_view_cameras(client, supervisor, camera):
    r = client.get("/cameras", headers=supervisor["headers"])
    assert r.status_code == 200
    assert r.json()["total"] == 1
    d = client.get(f"/cameras/{camera.camera_id}", headers=supervisor["headers"])
    assert d.status_code == 200
    assert d.json()["label"] == "Test Camera"


def test_view_unknown_camera_is_404(client, supervisor):
    r = client.get(f"/cameras/{random_uuid()}", headers=supervisor["headers"])
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "camera_not_found"


def test_view_camera_with_malformed_id_is_422(client, supervisor):
    r = client.get("/cameras/not-a-uuid", headers=supervisor["headers"])
    assert r.status_code == 422


def test_admin_can_update_camera_partially(client, admin, camera):
    r = client.patch(f"/cameras/{camera.camera_id}", json={"status": "inactive", "location": "New place"},
                     headers=admin["headers"])
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "inactive"
    assert body["location"] == "New place"
    assert body["label"] == "Test Camera"  # untouched


def test_admin_can_clear_stream_url(client, admin):
    created = client.post("/cameras", json=NEW_CAMERA, headers=admin["headers"]).json()
    r = client.patch(f"/cameras/{created['camera_id']}", json={"stream_url": None}, headers=admin["headers"])
    assert r.status_code == 200
    assert r.json()["stream_url"] is None


def test_supervisor_cannot_update_camera(client, supervisor, camera):
    r = client.patch(f"/cameras/{camera.camera_id}", json={"label": "Hacked"}, headers=supervisor["headers"])
    assert r.status_code == 403


def test_update_unknown_camera_is_404(client, admin):
    r = client.patch(f"/cameras/{random_uuid()}", json={"label": "x"}, headers=admin["headers"])
    assert r.status_code == 404


def test_update_with_empty_body_is_422(client, admin, camera):
    r = client.patch(f"/cameras/{camera.camera_id}", json={}, headers=admin["headers"])
    assert r.status_code == 422


def test_update_label_to_null_is_422(client, admin, camera):
    r = client.patch(f"/cameras/{camera.camera_id}", json={"label": None}, headers=admin["headers"])
    assert r.status_code == 422


def test_create_camera_validation_errors(client, admin):
    bad_bodies = [
        {"location": "x"},                                   # missing label
        {"label": "", "location": "x"},                      # empty label
        {"label": "   ", "location": "x"},                   # blank label
        {"label": "x", "location": "x", "stream_url": "ftp://nope"},   # bad scheme
        {"label": "x", "location": "x", "status": "broken"},           # bad status
        {"label": "x", "location": "x", "color": "red"},               # unknown field
    ]
    for body in bad_bodies:
        r = client.post("/cameras", json=body, headers=admin["headers"])
        assert r.status_code == 422, body
        err = r.json()["error"]
        assert err["code"] == "validation_error"
        assert err["details"]
