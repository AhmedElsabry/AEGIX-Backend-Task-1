# AEGIX Backend v0.1 - API documentation

Interactive docs (generated from the code, always up to date) are available while the server runs:
**Swagger UI** `http://127.0.0.1:8000/docs` - **ReDoc** `http://127.0.0.1:8000/redoc` - **OpenAPI JSON** `/openapi.json`.
In Swagger UI click **Authorize**, enter the email as *username* and the password, and every request is authenticated.

This page is the human-readable contract: the agreed conventions, who may do what, and every endpoint.

---

## 1. Agreed conventions (the same in every request and response)

| Topic | Decision |
|---|---|
| IDs | UUID (as in the ERD). |
| Violation types (`violation_type`) | `missing_ppe`, `zone_entry`, `fall_indicator`. These are the ERD / class-diagram `EventType` values in lowercase. `fall_indicator` is **reserved** for the planned fall capability (proposal Sections 4 and 11): accepted by the API, but no claim is made about it. |
| Time (`occurred_at`, `created_at`, ...) | ISO 8601 **with a timezone**, e.g. `2026-11-24T10:30:00Z` or `2026-11-24T12:30:00+02:00`. A value with no timezone is rejected. Stored and returned in **UTC**. `occurred_at` must not be in the future (60 s tolerance for clock difference). |
| `confidence` | Number from `0.0` to `1.0`, both inclusive. (`87` or `-0.1` is rejected.) |
| Violation status | `new` -> `confirmed` or `false_alarm`. A new violation is always `new`. A review decision is final in v0.1. |
| Camera status | `active`, `inactive`. |
| Roles | `admin`, `supervisor`, `field_worker` (the ERD `role` attribute). `field_worker` exists but has no access in v0.1. |
| Pagination | `page` (>= 1, default 1) and `page_size` (1-100, default 20). Response has `items`, `total`, `page`, `page_size`, `pages`. Newest `occurred_at` first. |
| Unknown JSON fields | Rejected with 422 (they are never silently ignored). |

### Error format (every error, every endpoint)

```json
{ "error": { "code": "validation_error", "message": "The request is not valid.", "details": [ ... ] } }
```

| HTTP | `code` | When |
|---|---|---|
| 401 | `not_authenticated` | No Bearer token sent. |
| 401 | `invalid_credentials` | Wrong email or password (same message for both, on purpose). |
| 401 | `invalid_token` | Token is malformed, wrongly signed, or its user no longer exists. |
| 401 | `token_expired` | Token expired - log in again. |
| 403 | `forbidden` | Valid token, but the role is not allowed. `details` shows `your_role` and `allowed_roles`. |
| 404 | `camera_not_found` | Camera id does not exist (also when submitting a violation for a missing camera). |
| 404 | `violation_not_found` | Violation id does not exist. |
| 404 | `not_found` | Unknown URL. |
| 409 | `invalid_status_transition` | Reviewing a violation that is no longer `new`. |
| 422 | `validation_error` | Invalid body / query / path. `details` is a list of `{in, field, message}`, one per problem. |

Check order: **token (401) -> role (403) -> input validation (422) -> existence (404) -> state (409)**.

---

## 2. Who can do what

| Endpoint | admin | supervisor | field_worker | no token |
|---|:-:|:-:|:-:|:-:|
| `POST /auth/login` | yes | yes | yes | yes |
| `GET /auth/me` | yes | yes | yes | 401 |
| `POST /cameras` | **yes** | 403 | 403 | 401 |
| `PATCH /cameras/{id}` | **yes** | 403 | 403 | 401 |
| `GET /cameras`, `GET /cameras/{id}` | yes | yes | 403 | 401 |
| `POST /violations` (submit) | yes | yes | 403 | 401 |
| `GET /violations`, `GET /violations/{id}` | yes | yes | 403 | 401 |
| `PATCH /violations/{id}/status` (review) | yes | yes | 403 | 401 |

This follows the revised use-case document: the supervisor reviews violations, and the same person holds admin rights (so the admin can do everything a supervisor can, plus manage cameras).

### Who may submit a violation during the demo, and the future AI service

* **Now (v0.1, demo):** a violation is submitted by a **logged-in human user** (admin or supervisor) with their JWT (`Authorization: Bearer ...`). The submitter is stored in `violations.created_by`. This exists only so the flow can be tried without the AI service.
* **Later (when the AI engine is connected):** the AI service is an internal system component, not a user. It will authenticate with its **own service credential** (planned: a static API key sent in an `X-Service-Key` header, stored hashed, with its own `service` principal and permission to call only the "submit violation" endpoint). It will **not** use a user account, will never hold a user JWT, and a user JWT will not be accepted as "the AI". Violations from the AI will have `created_by = NULL`. **This is documented only; it is not implemented in v0.1.**

---

## 3. Endpoints

Base URL: `http://127.0.0.1:8000`

### `POST /auth/login`
Content-Type `application/x-www-form-urlencoded` (this is the OAuth2 password form, so Swagger's *Authorize* button works). Fields: `username` (the email) and `password`.

```bash
curl -X POST http://127.0.0.1:8000/auth/login \
  -d "username=supervisor@aegix.test&password=Supervisor-Demo-123"
```
`200` -> `{"access_token": "<jwt>", "token_type": "bearer", "expires_in": 3600, "user": {"user_id": "...", "full_name": "...", "email": "...", "role": "supervisor"}}`

Passwords are stored as bcrypt hashes. Tokens are HS256 JWTs (`sub` = user id, `role`, `iat`, `exp`), valid for `ACCESS_TOKEN_EXPIRE_MINUTES` (default 60).

### `GET /auth/me`
Returns the current user. Useful to check a token.

### Cameras (camera data only - no stream is ever opened)

| Method + path | Body | Success |
|---|---|---|
| `POST /cameras` | `{"label": "Gate B", "location": "Warehouse gate", "stream_url": "rtsp://...", "status": "active"}` - `label`, `location` required; `stream_url` optional (must start with `rtsp://`, `rtmp://`, `http://`, `https://`); `status` defaults to `active` | `201` camera |
| `GET /cameras` | - | `200` `{"items": [...], "total": n}` |
| `GET /cameras/{camera_id}` | - | `200` camera |
| `PATCH /cameras/{camera_id}` | any of `label`, `location`, `stream_url` (`null` clears it), `status`; at least one field | `200` camera |

Camera object:
```json
{
  "camera_id": "6835894c-06c2-4cf1-9ace-8e6c3f811208",
  "label": "Assembly Line 1 Camera",
  "location": "Production hall - line 1",
  "stream_url": "rtsp://camera-line-1.local/stream",
  "status": "active",
  "created_at": "2026-11-24T17:26:51.204999Z",
  "updated_at": "2026-11-24T17:26:51.204999Z"
}
```

### `POST /violations` - submit a test violation
```json
{
  "camera_id": "6835894c-06c2-4cf1-9ace-8e6c3f811208",
  "violation_type": "missing_ppe",
  "occurred_at": "2026-11-24T10:30:00Z",
  "confidence": 0.87,
  "evidence_ref": "evidence/demo-001.jpg"
}
```
All fields required except `evidence_ref` (an optional text reference; **no file upload** in v0.1). `status` cannot be sent: it always starts as `new`.
`201` -> the violation (below). `404 camera_not_found` if the camera does not exist; `422` for invalid data.

### `GET /violations` - list
Query parameters (all optional, combinable): `page`, `page_size`, `camera_id`, `status` (`new|confirmed|false_alarm`), `violation_type`.
`GET /violations?camera_id=<uuid>&status=new&page=1&page_size=20`

```json
{
  "items": [
    {
      "violation_id": "c80e3261-53b8-49a9-81b6-e4b136f215ea",
      "camera_id": "6835894c-06c2-4cf1-9ace-8e6c3f811208",
      "violation_type": "missing_ppe",
      "occurred_at": "2026-11-24T22:25:45.044426Z",
      "confidence": 0.91,
      "evidence_ref": "evidence/demo-001.jpg",
      "status": "confirmed",
      "created_by": "11cbb7ba-768c-4a3e-8c25-1d3f3da71361",
      "created_at": "2026-11-24T22:27:45.046512Z",
      "reviewed_by": "11cbb7ba-768c-4a3e-8c25-1d3f3da71361",
      "reviewed_at": "2026-11-24T22:27:45.072995Z",
      "review_note": "Confirmed in demo"
    }
  ],
  "total": 2, "page": 1, "page_size": 1, "pages": 2
}
```
A page past the end returns `200` with an empty `items` list.

### `GET /violations/{violation_id}`
`200` -> the violation object above. `404 violation_not_found`, or `422` if the id is not a UUID.

### `PATCH /violations/{violation_id}/status` - review
```json
{ "status": "confirmed", "note": "Checked on site" }
```
`status` must be `confirmed` or `false_alarm` (sending `new` or anything else is `422`). `note` is optional (max 500 chars).
Success `200` -> the updated violation, with `reviewed_by` (the logged-in user), `reviewed_at` and `review_note` filled in.
`409 invalid_status_transition` if the violation was already reviewed - the first decision is kept. The row is locked while reviewing, so two supervisors acting at the same moment cannot overwrite each other.

### `GET /health`
`{"status": "ok"}` - no authentication; for checking that the server is up.

---

## 4. How this maps to the ERD

The task asks for **Users, Cameras and Violations**. The ERD has no table named VIOLATION: the equivalent is `SAFETY_EVENT`, which is much richer (sessions, rules, evidence, tracking). For v0.1 the `violations` table is a deliberately **simplified SAFETY_EVENT**.

| ERD | v0.1 | Notes |
|---|---|---|
| `USER` (`user_id`, `full_name`, `email`, `password_hash`, `role`, `created_at`) | `users` | Same columns. |
| `CAMERA` (`camera_id`, `label`, `location`, `stream_url`, `status`) | `cameras` | Same columns, plus `created_at`, `updated_at`. `status` = `active`/`inactive` (the ERD does not define the values). `stream_url` is only stored. |
| `SAFETY_EVENT` (`event_id`, `event_type`, `status`, `created_at`, ...) | `violations` (`violation_id`, `violation_type`, `status`, `created_at`, ...) | `event_type` -> `violation_type` with the same three values (lowercase). |
| `SAFETY_EVENT.status` = POTENTIAL / CONFIRMED / REJECTED / CLOSED | `new` / `confirmed` / `false_alarm` | **The task fixes these names.** Equivalent to POTENTIAL / CONFIRMED / REJECTED. `CLOSED` belongs to the later assignment and field-action workflow. |
| `SAFETY_EVENT.camera` (reached through `ANALYSIS_SESSION.camera_id`) | `violations.camera_id` FK | Direct link, because there are no analysis sessions in v0.1. |
| `EVENT_REVIEW` (`reviewer_id`, `decision`, `note`, `reviewed_at`) | `violations.reviewed_by`, `reviewed_at`, `review_note` | One review per violation in v0.1 (the ERD allows many). |
| `EVIDENCE` (`snapshot_uri`, `clip_uri`) | `violations.evidence_ref` | Optional text reference, as the task says. |
| `confidence` (on `DETECTION`) | `violations.confidence` | Stored on the violation because there are no detections in v0.1. |

**Not implemented on purpose (out of the task scope):** `ZONE`, `PPE_REQUIREMENT`, `RULE`, `ANALYSIS_SESSION`, `TRACKED_PERSON`, `DETECTION`, `EVIDENCE`, `EVENT_REVIEW`, `EVENT_ASSIGNMENT`, `FIELD_ACTION`, `ALERT_NOTIFICATION`; `risk_score`, `severity`, `explanation`. They can be added later with new Alembic migrations without changing the three existing tables' meaning.

Extra integrity added in the database itself: allowed values for `role` / `status` / `violation_type` (CHECK), `confidence` between 0 and 1 (CHECK), and "a violation is `new` if and only if it has no reviewer and no review time" (CHECK).
