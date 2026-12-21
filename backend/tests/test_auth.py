"""Local sign-in: session cookie, forged demo header, expiry, deactivation, and login delay."""

import psycopg
from fastapi.testclient import TestClient

from app.config import Settings
from conftest import DIRECTOR_PASSWORD, DIRECTOR_USERNAME, activate_director


def test_local_mode_rejects_a_forged_demo_header(app: TestClient):
    response = app.get("/api/me", headers={"X-Demo-User": "director"})
    assert response.status_code == 401


def test_activate_setup_sets_the_session_cookie(app: TestClient):
    activate_director(app)

    me = app.get("/api/me")
    assert me.status_code == 200
    body = me.json()
    assert body["name"] == DIRECTOR_USERNAME
    assert body["role"] == "director"
    assert body["may_upload"] is True
    assert "all-employees" in body["groups"]


def test_login_sets_the_session_cookie(app: TestClient):
    activate_director(app)
    app.post("/api/logout")

    response = app.post(
        "/api/login", json={"username": DIRECTOR_USERNAME, "password": DIRECTOR_PASSWORD}
    )
    assert response.status_code == 200
    assert response.cookies.get("clearance_session")
    assert app.get("/api/me").status_code == 200


def test_expired_session_gets_401(app: TestClient, settings: Settings):
    activate_director(app)
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        conn.execute("UPDATE sessions SET expires_at = now() - interval '1 second'")

    assert app.get("/api/me").status_code == 401


def test_deactivated_account_gets_401(app: TestClient, settings: Settings):
    activate_director(app)
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        conn.execute("UPDATE users SET active = false")

    assert app.get("/api/me").status_code == 401


def test_logout_ends_the_session(app: TestClient):
    activate_director(app)
    assert app.post("/api/logout").status_code == 200
    assert app.get("/api/me").status_code == 401


def test_correct_password_is_refused_during_the_login_wait(app: TestClient):
    activate_director(app)
    app.post("/api/logout")

    for _ in range(5):
        failed = app.post(
            "/api/login",
            json={"username": DIRECTOR_USERNAME, "password": "wrong-password-here"},
        )
        assert failed.status_code == 401

    blocked = app.post(
        "/api/login", json={"username": DIRECTOR_USERNAME, "password": DIRECTOR_PASSWORD}
    )
    assert blocked.status_code == 401
    assert app.get("/api/me").status_code == 401
