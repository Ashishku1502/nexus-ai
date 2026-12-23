from app.main import app  # noqa: F401
from conftest import signup

API = "/api/v1"


def test_failed_apply_keeps_approval_retryable(client, monkeypatch):
    h = signup(client, "retry@example.com")
    pid = client.post(f"{API}/projects", headers=h,
                      json={"name": "R", "workspace_name": "demo-app"}).json()["id"]
    tid = client.post(f"{API}/projects/{pid}/tasks", headers=h,
                      json={"description": "Investigate the login bug in auth"}).json()["task_id"]
    url = f"{API}/approvals/{client.get(f'{API}/tasks/{tid}', headers=h).json()['approvals'][0]['id']}/decision"

    def boom(*args, **kwargs):
        raise RuntimeError("push failed")

    monkeypatch.setattr("app.routers.approvals.push_branch_and_create_pr", boom)
    assert client.post(url, headers=h, json={"decision": "approve"}).status_code == 502
    body = client.get(f"{API}/tasks/{tid}", headers=h).json()
    assert body["approvals"][0]["status"] == "pending"
    assert body["task"]["status"] == "awaiting_approval"

    monkeypatch.setattr("app.routers.approvals.push_branch_and_create_pr", lambda *a: None)
    assert client.post(url, headers=h, json={"decision": "approve"}).status_code == 200
