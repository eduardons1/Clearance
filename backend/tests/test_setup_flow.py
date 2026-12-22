"""First-run battery: setup code, activation, sign-in, groups, and an invite key."""

import pytest
from fastapi.testclient import TestClient

from app import admin
from app.config import Settings
from conftest import DIRECTOR_PASSWORD, DIRECTOR_USERNAME, EMPLOYEE_PASSWORD, make_client


def _setup_code(capsys: pytest.CaptureFixture[str]) -> str:
    admin.main(["setup"])
    printed = capsys.readouterr().out.strip().splitlines()
    return printed[-1]


def test_setup_activation_groups_and_invite(
    app: TestClient,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    monkeypatch.setenv("DATABASE_URL", settings.database_url)
    code = _setup_code(capsys)

    activated = app.post(
        "/api/activate/setup",
        json={"code": code, "username": DIRECTOR_USERNAME, "password": DIRECTOR_PASSWORD},
    )
    assert activated.status_code == 200
    assert activated.cookies.get("clearance_session")

    spent = app.post(
        "/api/activate/setup",
        json={"code": code, "username": "other", "password": DIRECTOR_PASSWORD},
    )
    assert spent.status_code == 400

    app.post("/api/logout")
    login = app.post(
        "/api/login", json={"username": DIRECTOR_USERNAME, "password": DIRECTOR_PASSWORD}
    )
    assert login.status_code == 200
    me = app.get("/api/me").json()
    assert me["role"] == "director"
    assert me["groups"] == ["all-employees"]

    with pytest.raises(SystemExit, match="active director"):
        admin.main(["setup"])

    for key, name in (("hr", "HR"), ("finance", "Finance")):
        created = app.post("/api/admin/groups", json={"key": key, "name": name})
        assert created.status_code == 201
        assert created.json() == {"key": key, "name": name}
    duplicate = app.post("/api/admin/groups", json={"key": "hr", "name": "HR again"})
    assert duplicate.status_code == 409

    invited = app.post(
        "/api/admin/users",
        json={
            "username": "alex",
            "role": "employee",
            "may_upload": False,
            "groups": ["hr"],
        },
    )
    assert invited.status_code == 201
    invite_key = invited.json()["key"]

    employee = make_client(app)
    joined = employee.post(
        "/api/activate/invite",
        json={"username": "alex", "key": invite_key, "password": EMPLOYEE_PASSWORD},
    )
    assert joined.status_code == 200
    employee.post("/api/logout")
    employee_login = employee.post(
        "/api/login", json={"username": "alex", "password": EMPLOYEE_PASSWORD}
    )
    assert employee_login.status_code == 200
    body = employee.get("/api/me").json()
    assert body["role"] == "employee"
    assert body["groups"] == ["all-employees", "hr"]

    again = employee.post(
        "/api/activate/invite",
        json={"username": "alex", "key": invite_key, "password": EMPLOYEE_PASSWORD},
    )
    assert again.status_code == 400


def test_a_new_setup_code_replaces_the_previous_one(
    app: TestClient,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    monkeypatch.setenv("DATABASE_URL", settings.database_url)
    first = _setup_code(capsys)
    second = _setup_code(capsys)

    stale = app.post(
        "/api/activate/setup",
        json={"code": first, "username": DIRECTOR_USERNAME, "password": DIRECTOR_PASSWORD},
    )
    assert stale.status_code == 400

    fresh = app.post(
        "/api/activate/setup",
        json={"code": second, "username": DIRECTOR_USERNAME, "password": DIRECTOR_PASSWORD},
    )
    assert fresh.status_code == 200
    assert app.get("/api/me").json()["role"] == "director"
