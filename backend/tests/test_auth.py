from datetime import timedelta

import jwt
from alembic.script import ScriptDirectory

from app.core.config import get_settings
from app.core.database import engine
from app.core.types import utcnow
from tests.conftest import PASSWORD, alembic_config


def test_health(client):
    head = ScriptDirectory.from_config(alembic_config()).get_current_head()
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {
        "status": "ok",
        "database": engine.dialect.name,
        "schema_revision": head,
    }


def test_login_success_returns_token_and_user(client, admin_headers):
    resp = client.get("/api/v1/auth/me", headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["email"] == "admin@test.example"
    assert body["role"] == "admin"
    assert "hashed_password" not in body


def test_login_wrong_password_and_unknown_email_same_response(client, admin_headers):
    wrong = client.post(
        "/api/v1/auth/login", json={"email": "admin@test.example", "password": "nope-nope"}
    )
    unknown = client.post(
        "/api/v1/auth/login", json={"email": "ghost@test.example", "password": PASSWORD}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_me_requires_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401


def test_tampered_and_expired_tokens_rejected(client, admin_headers):
    token = admin_headers["Authorization"].split()[1]
    tampered = token[:-2] + ("aa" if token[-2:] != "aa" else "bb")
    resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tampered}"})
    assert resp.status_code == 401

    s = get_settings()
    claims = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
    claims["exp"] = utcnow() - timedelta(minutes=1)
    expired = jwt.encode(claims, s.jwt_secret, algorithm=s.jwt_algorithm)
    resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert resp.status_code == 401


def test_alg_none_token_rejected(client, admin_headers):
    token = admin_headers["Authorization"].split()[1]
    claims = jwt.decode(token, options={"verify_signature": False})
    forged = jwt.encode(claims, key=None, algorithm="none")
    resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert resp.status_code == 401


def test_admin_creates_user_and_duplicate_conflicts(client, admin_headers):
    body = {
        "email": "New.Staff@Test.example",
        "full_name": "New Staff",
        "password": "Another-Pass-1",
        "role": "staff",
    }
    first = client.post("/api/v1/users", json=body, headers=admin_headers)
    assert first.status_code == 201
    assert first.json()["email"] == "new.staff@test.example"  # normalised
    dup = client.post("/api/v1/users", json=body, headers=admin_headers)
    assert dup.status_code == 409

    login = client.post(
        "/api/v1/auth/login", json={"email": "new.staff@test.example", "password": "Another-Pass-1"}
    )
    assert login.status_code == 200


def test_staff_cannot_manage_users(client, staff_headers):
    body = {"email": "x@test.example", "full_name": "X", "password": "Password-123"}
    assert client.post("/api/v1/users", json=body, headers=staff_headers).status_code == 403
    assert client.get("/api/v1/users", headers=staff_headers).status_code == 403


def test_short_password_rejected(client, admin_headers):
    body = {"email": "y@test.example", "full_name": "Y", "password": "short"}
    assert client.post("/api/v1/users", json=body, headers=admin_headers).status_code == 422
