"""Director admin routes: invites, groups, and the employee 403."""

from fastapi.testclient import TestClient

from conftest import activate_director, make_client

EMPLOYEE_PASSWORD = "employee-password"


def invite_employee(director: TestClient, username: str = "alex") -> dict:
    response = director.post(
        "/api/admin/users",
        json={
            "username": username,
            "role": "employee",
            "may_upload": False,
            "groups": [],
        },
    )
    assert response.status_code == 201
    return response.json()


def employee_client(app: TestClient, username: str, key: str) -> TestClient:
    client = TestClient(app.app, base_url="http://localhost")
    response = client.post(
        "/api/activate/invite",
        json={"username": username, "key": key, "password": EMPLOYEE_PASSWORD},
    )
    assert response.status_code == 200
    return client


def test_employee_gets_403_on_admin_routes(app: TestClient):
    activate_director(app)
    invited = invite_employee(app)
    employee = employee_client(app, "alex", invited["key"])

    user_id = invited["id"]
    assert employee.get("/api/admin/users").status_code == 403
    assert employee.get("/api/admin/groups").status_code == 403
    assert employee.post("/api/admin/users", json={}).status_code == 403
    assert employee.post("/api/admin/groups", json={}).status_code == 403
    assert employee.post(f"/api/admin/users/{user_id}/reset-key").status_code == 403
    assert employee.delete(f"/api/admin/users/{user_id}/invite").status_code == 403
    access = employee.put(
        f"/api/admin/users/{user_id}/access", json={"groups": [], "may_upload": True}
    )
    assert access.status_code == 403
    assert employee.post(f"/api/admin/users/{user_id}/deactivate").status_code == 403
    assert employee.post(f"/api/admin/users/{user_id}/activate").status_code == 403


def test_director_invites_and_employee_activates(app: TestClient):
    activate_director(app)
    invited = invite_employee(app)
    assert invited["key"]
    employee = employee_client(app, "alex", invited["key"])

    me = employee.get("/api/me")
    assert me.status_code == 200
    body = me.json()
    assert body["name"] == "alex"
    assert body["role"] == "employee"
    assert body["may_upload"] is False
    assert body["groups"] == ["all-employees"]


def test_cancelled_invite_key_fails(app: TestClient):
    activate_director(app)
    invited = invite_employee(app)
    cancelled = app.delete(f"/api/admin/users/{invited['id']}/invite")
    assert cancelled.status_code == 204

    response = app.post(
        "/api/activate/invite",
        json={"username": "alex", "key": invited["key"], "password": EMPLOYEE_PASSWORD},
    )
    assert response.status_code == 400


def test_used_invite_key_fails(app: TestClient):
    activate_director(app)
    invited = invite_employee(app)
    employee_client(app, "alex", invited["key"])

    again = app.post(
        "/api/activate/invite",
        json={"username": "alex", "key": invited["key"], "password": EMPLOYEE_PASSWORD},
    )
    assert again.status_code == 400


def test_last_director_cannot_be_deactivated(app: TestClient):
    activate_director(app)
    me = app.get("/api/me").json()
    response = app.post(f"/api/admin/users/{me['id']}/deactivate")
    assert response.status_code == 400
    assert app.get("/api/me").status_code == 200


def test_employee_without_may_upload_cannot_upload(app: TestClient):
    activate_director(app)
    invited = invite_employee(app)
    employee = employee_client(app, "alex", invited["key"])
    response = employee.post(
        "/api/documents",
        files={"file": ("note.md", b"# Note\n\nHello.\n", "text/markdown")},
        data={"groups": ["all-employees"]},
    )
    assert response.status_code == 403
    assert employee.get("/api/documents").json() == []

    unsupported = employee.post(
        "/api/documents",
        files={"file": ("note.exe", b"MZ", "application/octet-stream")},
        data={"groups": ["all-employees"]},
    )
    assert unsupported.status_code == 403
    assert employee.get("/api/documents").json() == []


def test_director_changes_groups_and_upload_permission(app: TestClient):
    activate_director(app)
    app.post("/api/admin/groups", json={"key": "hr", "name": "HR"})
    invited = invite_employee(app)
    employee = employee_client(app, "alex", invited["key"])
    url = f"/api/admin/users/{invited['id']}/access"

    changed = app.put(url, json={"groups": ["hr"], "may_upload": True})
    assert changed.status_code == 200
    me = employee.get("/api/me").json()
    assert (me["groups"], me["may_upload"]) == (["all-employees", "hr"], True)

    # an unknown group changes nothing, not even the upload permission
    assert app.put(url, json={"groups": ["nope"], "may_upload": False}).status_code == 400
    assert employee.get("/api/me").json() == me

    assert app.put(url, json={"groups": [], "may_upload": False}).status_code == 200
    me = employee.get("/api/me").json()
    assert (me["groups"], me["may_upload"]) == (["all-employees"], False)


def test_reset_key_invalidates_the_old_password(app: TestClient):
    activate_director(app)
    invited = invite_employee(app)
    employee_client(app, "alex", invited["key"])

    reset = app.post(f"/api/admin/users/{invited['id']}/reset-key")
    assert reset.status_code == 200

    login = app.post(
        "/api/login", json={"username": "alex", "password": EMPLOYEE_PASSWORD}
    )
    assert login.status_code == 401


def test_reset_key_lets_the_user_choose_a_new_password(app: TestClient):
    activate_director(app)
    invited = invite_employee(app)
    employee_client(app, "alex", invited["key"])

    reset = app.post(f"/api/admin/users/{invited['id']}/reset-key")
    assert reset.status_code == 200
    new_key = reset.json()["key"]
    new_password = "new-employee-password"

    activated = app.post(
        "/api/activate/invite",
        json={"username": "alex", "key": new_key, "password": new_password},
    )
    assert activated.status_code == 200

    app.post("/api/logout")
    login = app.post("/api/login", json={"username": "alex", "password": new_password})
    assert login.status_code == 200


def test_reset_account_shows_as_pending(app: TestClient):
    activate_director(app)
    invited = invite_employee(app)
    employee_client(app, "alex", invited["key"])

    reset = app.post(f"/api/admin/users/{invited['id']}/reset-key")
    assert reset.status_code == 200

    users = {row["username"]: row for row in app.get("/api/admin/users").json()}
    assert users["alex"]["pending"] is True


def test_director_can_be_deactivated_when_another_exists(app: TestClient):
    activate_director(app)
    invited = app.post(
        "/api/admin/users",
        json={
            "username": "second-director",
            "role": "director",
            "may_upload": True,
            "groups": [],
        },
    )
    assert invited.status_code == 201
    second = employee_client(app, "second-director", invited.json()["key"])
    second_id = invited.json()["id"]

    deactivated = app.post(f"/api/admin/users/{second_id}/deactivate")
    assert deactivated.status_code == 200
    assert second.get("/api/me").status_code == 401


def test_deactivated_employee_can_be_reactivated(app: TestClient):
    activate_director(app)
    invited = invite_employee(app)
    employee_client(app, "alex", invited["key"])
    assert app.post(f"/api/admin/users/{invited['id']}/deactivate").status_code == 200

    reactivated = app.post(f"/api/admin/users/{invited['id']}/activate")
    assert reactivated.status_code == 200
    assert reactivated.json()["active"] is True
    again = make_client(app).post(
        "/api/login", json={"username": "alex", "password": EMPLOYEE_PASSWORD}
    )
    assert again.status_code == 200
