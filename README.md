# AEGIX Backend v0.1

First backend version for AEGIX (AI-powered industrial safety monitoring), built with **FastAPI + PostgreSQL + SQLAlchemy + Alembic**.

You can try the whole main path from the API alone (no website, no app, no AI model):

**login -> submit a test violation -> list it -> view it -> confirm it -> proof that the change is saved in the database**

Out of scope for this task: frontend, mobile app, AI model, camera streaming, notifications, risk scoring, image upload.

Tested with Python 3.12 and PostgreSQL 16 (Python 3.11+ and PostgreSQL 15+ should work).

---

## 1. Requirements

* Python 3.11 or newer
* PostgreSQL 15 or newer - **either** Docker (easiest, below) **or** a local install
* Git

## 2. Setup (about 5 minutes)

```bash
# 1) get the code and enter the folder
git clone <repo-url> aegix-backend
cd aegix-backend

# 2) create and activate a virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1         # Windows PowerShell:  .venv\Scripts\Activate.ps1
                                   # Windows cmd:         .venv\Scripts\activate.bat

# 3) install the dependencies
pip install -r requirements.txt

# 4) create your .env from the template
cp .env.example .env               # Windows: copy .env.example .env

# 5) put a real random SECRET_KEY into .env  (the app refuses to start with the placeholder)
python -c "import secrets; print(secrets.token_hex(32))"
#    -> copy the printed value and replace the SECRET_KEY=... line in .env

# 6) start PostgreSQL (Docker). It also creates the extra "aegix_test" database used by the tests.
docker compose up -d db
#    Without Docker: create a user + two databases (aegix and aegix_test) in your local PostgreSQL
#    and set DATABASE_URL / TEST_DATABASE_URL in .env to match.

# 7) create the tables (Alembic migration) and the demo data
alembic upgrade head
python -m app.seed

# 8) run the API
uvicorn app.main:app --reload
```

The API is now at **http://127.0.0.1:8000** and the interactive docs at **http://127.0.0.1:8000/docs**.

> If `docker compose up` was already run before this version of the project, the `aegix_test` database may not exist (it is only created the first time).
> Create it once: `docker compose exec db psql -U aegix -d aegix -c "CREATE DATABASE aegix_test;"`

### Demo data (created by `python -m app.seed`, safe to run again)

| What | Value |
|---|---|
| Admin | `admin@aegix.test` / `Admin-Demo-123` |
| Supervisor | `supervisor@aegix.test` / `Supervisor-Demo-123` |
| Cameras | `Gate A Camera`, `Assembly Line 1 Camera` |

The passwords come from `.env` (`SEED_*`). They are demo-only values.

## 3. Run the demo (the main path, step by step)

With the API running (step 8), open a **second terminal** in the project folder, activate the virtualenv, and run:

```bash
python -m scripts.demo
```

It logs in, submits a violation, lists and views it, confirms it, and then **reads the row directly from PostgreSQL** to prove the change was saved. Every step prints `[OK]`; the last line is `DEMO PASSED: all checks OK`.

You can do the same by hand in the browser: open `/docs`, click **Authorize**, log in as the supervisor, then try `GET /cameras` -> `POST /violations` -> `GET /violations` -> `PATCH /violations/{id}/status`.
To see the saved row yourself:

```bash
docker compose exec db psql -U aegix -d aegix \
  -c "SELECT violation_id, status, reviewed_by, reviewed_at FROM violations ORDER BY created_at DESC LIMIT 5;"
```

## 4. Run the tests

```bash
pytest
```

88 tests, about 40 seconds. They use the separate `aegix_test` database (created through the Alembic migrations, wiped between tests; the suite refuses to run against a database whose name does not end with `_test`). They cover:

* the main path (login -> submit -> list -> view -> confirm -> checked in the database)
* wrong data (confidence out of range, unknown type, time without timezone / in the future, unknown camera, missing or extra fields, bad ids, bad query values)
* permissions (no token, garbage / expired / forged token, wrong role: supervisor cannot manage cameras, field worker is refused everywhere)
* review rules (cannot review twice, two reviewers at the same moment -> one wins, cannot set an invalid status), pagination, filters, and the standard error format.

## 5. Postman

Import both files from `postman/`:

* `AEGIX.postman_collection.json`
* `AEGIX.postman_environment.json` (select the **AEGIX Local** environment)

Then run the collection (Runner, or send the folders in order 1 -> 5). It stores the tokens and ids itself, has 44 built-in checks, and also includes the bad-request and permission cases. It was verified against the running API with Newman: 24 requests, 44 assertions, 0 failed.
(If you change the API, regenerate it with `python -m scripts.build_postman`.)

## 6. Documentation

* **[docs/API.md](docs/API.md)** - agreed conventions (violation types, time format, confidence range), permissions table, every endpoint with examples, error codes, how it maps to the ERD, and the plan for the future AI-service authentication.
* Swagger UI at `/docs`, ReDoc at `/redoc`.

## 7. Project layout

```
app/
  main.py          FastAPI app, routers, error handlers
  config.py        settings from .env
  database.py      engine + session
  models.py        tables: users, cameras, violations
  schemas.py       request/response models and all validation rules
  security.py      bcrypt password hashing, JWT
  deps.py          login check + role check (require_roles)
  errors.py        the single error format
  enums.py         the agreed vocabularies
  seed.py          demo data
  routers/         auth.py, cameras.py, violations.py
alembic/versions/  migrations (0001 creates the three tables)
tests/             pytest suite
scripts/           demo.py, build_postman.py
postman/           collection + environment
docs/API.md        API documentation
docker-compose.yml PostgreSQL for local development
.env.example       settings template (no real secrets)
```

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| `SECRET_KEY is still the placeholder` | Do step 5 (generate a key and put it in `.env`). |
| `connection refused` / `could not connect` | PostgreSQL is not running: `docker compose up -d db`, wait a few seconds. |
| `database "aegix_test" does not exist` | See the note under step 8. |
| Login returns 401 | Run `python -m app.seed`, and use the emails/passwords from `.env`. |
| Port 5432 already in use | Another PostgreSQL is running. Stop it, or change the port in `docker-compose.yml` and `DATABASE_URL`. |
| Start over with an empty database | `docker compose down -v`, then steps 6-7 again. |

## 9. Security notes

* Passwords are stored only as bcrypt hashes. Login gives the same error for "unknown email" and "wrong password".
* `.env` is git-ignored; `.env.example` has placeholders only. The demo passwords are for local demos - never reuse them.
* The AI service will use its own credential later (see `docs/API.md`, section 2). It is not part of v0.1.
