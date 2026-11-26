from datetime import timedelta

from app.security import create_access_token


def test_login_success_returns_token_and_user(client, supervisor):
    r = client.post("/auth/login", data={"username": "supervisor@aegix.test", "password": "Test-Password-123"})
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["role"] == "supervisor"
    assert "password" not in str(body).lower().replace("password_hash", "")  # no hash leaked
    assert "password_hash" not in body["user"]


def test_login_email_is_case_insensitive(client, supervisor):
    r = client.post("/auth/login", data={"username": "SUPERVISOR@AEGIX.TEST", "password": "Test-Password-123"})
    assert r.status_code == 200


def test_login_wrong_password_is_401(client, supervisor):
    r = client.post("/auth/login", data={"username": "supervisor@aegix.test", "password": "wrong"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_credentials"


def test_login_unknown_email_gives_same_error_as_wrong_password(client, supervisor):
    wrong_pw = client.post("/auth/login", data={"username": "supervisor@aegix.test", "password": "wrong"})
    unknown = client.post("/auth/login", data={"username": "nobody@aegix.test", "password": "wrong"})
    assert unknown.status_code == 401
    assert unknown.json() == wrong_pw.json()


def test_login_missing_fields_is_422(client):
    r = client.post("/auth/login", data={"username": "supervisor@aegix.test"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_passwords_are_stored_hashed(db, supervisor):
    from sqlalchemy import select
    from app.models import User
    stored = db.scalar(select(User.password_hash).where(User.email == "supervisor@aegix.test"))
    assert stored != "Test-Password-123"
    assert stored.startswith("$2")  # bcrypt


def test_me_requires_token(client):
    r = client.get("/auth/me")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "not_authenticated"
    assert r.headers["www-authenticate"] == "Bearer"


def test_me_with_valid_token(client, admin):
    r = client.get("/auth/me", headers=admin["headers"])
    assert r.status_code == 200
    assert r.json()["email"] == "admin@aegix.test"


def test_garbage_token_is_401(client):
    r = client.get("/auth/me", headers={"Authorization": "Bearer not.a.jwt"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_token"


def test_expired_token_is_401(client, admin):
    token = create_access_token(str(admin["user"].user_id), "admin", expires_delta=timedelta(seconds=-5))
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "token_expired"


def test_token_for_deleted_user_is_rejected(client):
    import uuid
    token = create_access_token(str(uuid.uuid4()), "admin")
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_token_signed_with_other_key_is_rejected(client, admin):
    import jwt
    forged = jwt.encode({"sub": str(admin["user"].user_id), "role": "admin", "exp": 4102444800},
                        "some-other-secret-key-0123456789abcdef", algorithm="HS256")
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401
