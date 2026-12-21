"""Director admin routes: invites, groups, and the employee 403."""

from fastapi.testclient import TestClient

from conftest import activate_director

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
    groups = employee.put(f"/api/admin/users/{user_id}/groups", json={"groups": []})
    assert groups.status_code == 403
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
