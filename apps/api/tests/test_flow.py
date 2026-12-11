import pytest
from app.sandbox import parse_test_command
from app.workspace import resolve_workspace
from conftest import signup

API = "/api/v1"


def test_end_to_end_propose_and_approve(client):
    h = signup(client, "dev@example.com")
    p = client.post(f"{API}/projects", headers=h,
                    json={"name": "Demo", "workspace_name": "demo-app", "test_command": "pytest -q"})
    assert p.status_code == 201
    r = client.post(f"{API}/projects/{p.json()['id']}/tasks", headers=h,
                    json={"description": "Investigate the login bug in auth, fix it and run tests"})
    assert r.status_code == 202
    tid = r.json()["task_id"]

    body = client.get(f"{API}/tasks/{tid}", headers=h).json()
    assert body["task"]["status"] == "awaiting_approval"
    res = body["task"]["result"]
    assert "hmac.compare_digest" in res["diff"]
    assert res["test"]["status"] == "not_run"                  # sandbox disabled: no fake pass
    assert res["effective_recommendation"] == "request_changes"  # unverified -> cannot be 'approve'

    agents = client.get(f"{API}/tasks/{tid}/agents", headers=h).json()
    assert [a["agent_name"] for a in agents] == ["repository", "investigator", "coding", "test", "security", "reviewer"]
    assert all(a["status"] == "completed" for a in agents)

    appr = body["approvals"][0]
    d = client.post(f"{API}/approvals/{appr['id']}/decision", headers=h, json={"decision": "approve"})
    assert d.status_code == 200 and d.json()["status"] == "approved"
    assert client.post(f"{API}/approvals/{appr['id']}/decision", headers=h, json={"decision": "reject"}).status_code == 409


def test_tenant_isolation(client):
    a, b = signup(client, "a@example.com"), signup(client, "b@example.com")
    pid = client.post(f"{API}/projects", headers=a, json={"name": "P", "workspace_name": "demo-app"}).json()["id"]
    tid = client.post(f"{API}/projects/{pid}/tasks", headers=a,
                      json={"description": "Investigate the login bug in auth"}).json()["task_id"]
    assert client.get(f"{API}/tasks/{tid}", headers=b).status_code == 404
    assert client.get(f"{API}/tasks/{tid}/agents", headers=b).status_code == 404
    assert client.post(f"{API}/projects/{pid}/tasks", headers=b,
                       json={"description": "Investigate the login bug in auth"}).status_code == 404


def test_requires_auth(client):
    assert client.get(f"{API}/projects").status_code == 401


def test_sandbox_allowlist():
    assert parse_test_command("pytest -q") == ["pytest", "-q"]
    for bad in ["rm -rf /", "pytest; rm -rf /", "pytest && curl x", "npm install"]:
        with pytest.raises(ValueError):
            parse_test_command(bad)


def test_workspace_traversal_blocked():
    with pytest.raises(ValueError):
        resolve_workspace("../")
