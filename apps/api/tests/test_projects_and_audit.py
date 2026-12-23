from conftest import signup

API = "/api/v1"


def test_patch_project_updates_settings_and_enforces_validation(client):
    h = signup(client, "projpatch@example.com")
    other = signup(client, "other-tenant@example.com")

    p = client.post(
        f"{API}/projects",
        headers=h,
        json={"name": "demo-app", "workspace_name": "demo-app", "test_command": "pytest -q"},
    ).json()
    pid = p["id"]

    updated = client.patch(
        f"{API}/projects/{pid}",
        headers=h,
        json={
            "github_repository": "https://github.com/octocat/Hello-World.git",
            "default_branch": "develop",
            "test_command": "python -m pytest -q",
        },
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["github_repository"] == "octocat/Hello-World"
    assert body["default_branch"] == "develop"
    assert body["test_command"] == "python -m pytest -q"

    bad_cmd = client.patch(f"{API}/projects/{pid}", headers=h, json={"test_command": "rm -rf /"})
    assert bad_cmd.status_code == 400

    assert client.patch(f"{API}/projects/{pid}", headers=other, json={"default_branch": "main"}).status_code == 404


def test_audit_logs_lists_org_events_and_isolates_tenants(client):
    a = signup(client, "audit-a@example.com")
    b = signup(client, "audit-b@example.com")

    p = client.post(
        f"{API}/projects",
        headers=a,
        json={"name": "demo-app", "workspace_name": "demo-app"},
    ).json()
    client.patch(f"{API}/projects/{p['id']}", headers=a, json={"default_branch": "main"})

    logs_a = client.get(f"{API}/audit-logs", headers=a)
    assert logs_a.status_code == 200
    actions_a = [row["action"] for row in logs_a.json()]
    assert "user.registered" in actions_a
    assert "project.created" in actions_a
    assert "project.updated" in actions_a

    logs_b = client.get(f"{API}/audit-logs", headers=b)
    assert logs_b.status_code == 200
    actions_b = [row["action"] for row in logs_b.json()]
    assert actions_b == ["user.registered"]


def test_auth_me_returns_user_and_org_roles(client):
    h = signup(client, "me-check@example.com")
    r = client.get(f"{API}/auth/me", headers=h)
    assert r.status_code == 200
    data = r.json()
    assert data["email"] == "me-check@example.com"
    assert len(data["organizations"]) == 1
    assert data["organizations"][0]["role"] == "owner"


def test_register_and_login_handle_whitespace_and_long_email(client):
    long_email = f"{'a' * 145}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": long_email, "password": "password123"})
    assert r.status_code == 201
    assert client.post(f"{API}/auth/register", json={"email": long_email, "password": "password123"}).status_code == 409

    login_ws = client.post(f"{API}/auth/login", json={"email": f"  {long_email.upper()}  ", "password": "password123"})
    assert login_ws.status_code == 200
    assert "access_token" in login_ws.json()
