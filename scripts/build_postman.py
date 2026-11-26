"""Generates postman/AEGIX.postman_collection.json and the environment file.

Run (only if you change the API):  python -m scripts.build_postman
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "postman"
SCHEMA = "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"


def script(lines):
    return {"listen": "test", "script": {"type": "text/javascript", "exec": lines}}


def req(name, method, path, token="supervisor_token", body=None, form=None, tests=None, auth=True, query=None, desc=""):
    url = {"raw": "{{base_url}}" + path, "host": ["{{base_url}}"], "path": [p for p in path.strip("/").split("/") if p]}
    if query:
        url["query"] = [{"key": k, "value": v} for k, v in query]
        url["raw"] += "?" + "&".join(f"{k}={v}" for k, v in query)
    item = {"name": name, "request": {"method": method, "header": [], "url": url, "description": desc}}
    if auth:
        item["request"]["auth"] = {"type": "bearer", "bearer": [{"key": "token", "value": "{{%s}}" % token, "type": "string"}]}
    else:
        item["request"]["auth"] = {"type": "noauth"}
    if body is not None:
        item["request"]["header"].append({"key": "Content-Type", "value": "application/json"})
        item["request"]["body"] = {"mode": "raw", "raw": json.dumps(body, indent=2),
                                   "options": {"raw": {"language": "json"}}}
    if form is not None:
        item["request"]["body"] = {"mode": "urlencoded", "urlencoded": [{"key": k, "value": v} for k, v in form]}
    if tests:
        item["event"] = [script(tests)]
    return item


def status_test(code, extra=None):
    lines = [f"pm.test('status is {code}', function () {{ pm.response.to.have.status({code}); }});"]
    return lines + (extra or [])


def error_test(code, error_code):
    return status_test(code, [
        f"pm.test('error code is {error_code}', function () {{ pm.expect(pm.response.json().error.code).to.eql('{error_code}'); }});"
    ])


VALID_VIOLATION = {
    "camera_id": "{{camera_id}}",
    "violation_type": "missing_ppe",
    "occurred_at": "{{occurred_at}}",
    "confidence": 0.87,
    "evidence_ref": "evidence/postman-001.jpg",
}

collection = {
    "info": {"name": "AEGIX Backend v0.1", "schema": SCHEMA,
             "description": "Run the folders in order (1 -> 5), or use the Collection Runner. "
                            "Select the 'AEGIX Local' environment first. Needs the API running and `python -m app.seed` done."},
    "event": [{"listen": "prerequest", "script": {"type": "text/javascript", "exec": [
        "// A valid 'occurred_at' = 5 minutes ago, in UTC ISO 8601",
        "pm.collectionVariables.set('occurred_at', new Date(Date.now() - 5*60*1000).toISOString());"]}}],
    "item": [
        {"name": "1. Auth", "item": [
            req("Login as admin", "POST", "/auth/login", auth=False,
                form=[("username", "{{admin_email}}"), ("password", "{{admin_password}}")],
                tests=status_test(200, ["pm.collectionVariables.set('admin_token', pm.response.json().access_token);"])),
            req("Login as supervisor", "POST", "/auth/login", auth=False,
                form=[("username", "{{supervisor_email}}"), ("password", "{{supervisor_password}}")],
                tests=status_test(200, ["pm.collectionVariables.set('supervisor_token', pm.response.json().access_token);"])),
            req("Who am I (supervisor)", "GET", "/auth/me", tests=status_test(200, [
                "pm.test('role is supervisor', function () { pm.expect(pm.response.json().role).to.eql('supervisor'); });"])),
            req("Login with wrong password (401)", "POST", "/auth/login", auth=False,
                form=[("username", "{{supervisor_email}}"), ("password", "wrong-password")],
                tests=error_test(401, "invalid_credentials")),
        ]},
        {"name": "2. Cameras", "item": [
            req("Create camera (admin)", "POST", "/cameras", token="admin_token",
                body={"label": "Postman Camera", "location": "Created from Postman", "stream_url": "rtsp://postman.local/stream"},
                tests=status_test(201, ["pm.collectionVariables.set('camera_id', pm.response.json().camera_id);"])),
            req("List cameras (supervisor)", "GET", "/cameras", tests=status_test(200, [
                "pm.test('has items', function () { pm.expect(pm.response.json().total).to.be.above(0); });"])),
            req("Get camera details", "GET", "/cameras/{{camera_id}}", tests=status_test(200)),
            req("Update camera (admin)", "PATCH", "/cameras/{{camera_id}}", token="admin_token",
                body={"location": "Updated from Postman"},
                tests=status_test(200, ["pm.test('location changed', function () { pm.expect(pm.response.json().location).to.eql('Updated from Postman'); });"])),
            req("Supervisor tries to create camera (403)", "POST", "/cameras",
                body={"label": "x", "location": "y"}, tests=error_test(403, "forbidden")),
        ]},
        {"name": "3. Violations - main path", "item": [
            req("Submit violation", "POST", "/violations", body=VALID_VIOLATION, tests=status_test(201, [
                "pm.collectionVariables.set('violation_id', pm.response.json().violation_id);",
                "pm.test('starts as new', function () { pm.expect(pm.response.json().status).to.eql('new'); });"])),
            req("List violations (filter camera + status)", "GET", "/violations",
                query=[("camera_id", "{{camera_id}}"), ("status", "new"), ("page", "1"), ("page_size", "20")],
                tests=status_test(200, ["pm.test('our violation is listed', function () { var ids = pm.response.json().items.map(function (v) { return v.violation_id; }); pm.expect(ids).to.include(pm.collectionVariables.get('violation_id')); });"])),
            req("Get violation details", "GET", "/violations/{{violation_id}}", tests=status_test(200)),
            req("Confirm violation", "PATCH", "/violations/{{violation_id}}/status",
                body={"status": "confirmed", "note": "Confirmed from Postman"},
                tests=status_test(200, ["pm.test('now confirmed', function () { pm.expect(pm.response.json().status).to.eql('confirmed'); });"])),
            req("Get again (change was saved)", "GET", "/violations/{{violation_id}}", tests=status_test(200, [
                "pm.test('still confirmed', function () { pm.expect(pm.response.json().status).to.eql('confirmed'); });",
                "pm.test('has reviewer', function () { pm.expect(pm.response.json().reviewed_by).to.not.eql(null); });"])),
            req("Review again (409)", "PATCH", "/violations/{{violation_id}}/status",
                body={"status": "false_alarm"}, tests=error_test(409, "invalid_status_transition")),
        ]},
        {"name": "4. Violations - bad requests", "item": [
            req("Confidence out of range (422)", "POST", "/violations", body={**VALID_VIOLATION, "confidence": 1.5},
                tests=error_test(422, "validation_error")),
            req("Unknown violation type (422)", "POST", "/violations", body={**VALID_VIOLATION, "violation_type": "no_helmet"},
                tests=error_test(422, "validation_error")),
            req("Timestamp without timezone (422)", "POST", "/violations",
                body={**VALID_VIOLATION, "occurred_at": "2026-11-24T10:30:00"}, tests=error_test(422, "validation_error")),
            req("Timestamp in the future (422)", "POST", "/violations",
                body={**VALID_VIOLATION, "occurred_at": "2099-01-01T00:00:00Z"}, tests=error_test(422, "validation_error")),
            req("Camera does not exist (404)", "POST", "/violations",
                body={**VALID_VIOLATION, "camera_id": "00000000-0000-0000-0000-000000000000"},
                tests=error_test(404, "camera_not_found")),
            req("Invalid status value (422)", "PATCH", "/violations/{{violation_id}}/status",
                body={"status": "new"}, tests=error_test(422, "validation_error")),
            req("Unknown violation id (404)", "GET", "/violations/00000000-0000-0000-0000-000000000000",
                tests=error_test(404, "violation_not_found")),
        ]},
        {"name": "5. Permissions", "item": [
            req("No token (401)", "GET", "/violations", auth=False, tests=error_test(401, "not_authenticated")),
            req("Garbage token (401)", "GET", "/violations", token="bad_token", tests=error_test(401, "invalid_token")),
        ]},
    ],
}

environment = {
    "name": "AEGIX Local",
    "values": [{"key": k, "value": v, "type": t, "enabled": True} for k, v, t in [
        ("base_url", "http://127.0.0.1:8000", "default"),
        ("admin_email", "admin@aegix.test", "default"),
        ("admin_password", "Admin-Demo-123", "secret"),
        ("supervisor_email", "supervisor@aegix.test", "default"),
        ("supervisor_password", "Supervisor-Demo-123", "secret"),
        ("bad_token", "not.a.valid.token", "default"),
    ]],
}

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    (OUT / "AEGIX.postman_collection.json").write_text(json.dumps(collection, indent=2) + "\n")
    (OUT / "AEGIX.postman_environment.json").write_text(json.dumps(environment, indent=2) + "\n")
    print("written to", OUT)
