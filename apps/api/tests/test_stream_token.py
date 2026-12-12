from app.security import create_stream_token
from conftest import signup

API = "/api/v1"


def _create_task(client, headers, name="Demo"):
    p = client.post(
        f"{API}/projects",
        headers=headers,
        json={"name": name, "workspace_name": "demo-app", "test_command": "pytest -q"},
    ).json()
    return client.post(
        f"{API}/projects/{p['id']}/tasks",
        headers=headers,
        json={"description": "Investigate the login bug in auth"},
    ).json()["task_id"]


def test_stream_token_valid_and_scoped(client):
    h = signup(client, "sse-owner@example.com")
    tid_a = _create_task(client, h, "A")
    tid_b = _create_task(client, h, "B")

    # Mint stream token for task A
    r = client.post(f"{API}/tasks/{tid_a}/stream-token", headers=h)
    assert r.status_code == 200
    st = r.json()["stream_token"]
    assert r.json()["expires_in"] == 60

    # Works for task A
    ev = client.get(f"{API}/tasks/{tid_a}/events?token={st}")
    assert ev.status_code == 200
    assert "event: end" in ev.text

    # Rejected for task B
    assert client.get(f"{API}/tasks/{tid_b}/events?token={st}").status_code == 401

    # Full login JWT rejected in ?token= query param
    raw_jwt = h["Authorization"].split(" ", 1)[1]
    assert client.get(f"{API}/tasks/{tid_a}/events?token={raw_jwt}").status_code == 401


def test_stream_token_expired_and_tenant_isolation(client):
    a = signup(client, "sse-a@example.com")
    b = signup(client, "sse-b@example.com")
    tid = _create_task(client, a, "OrgA")

    # Cross-tenant mint rejected with 404
    assert client.post(f"{API}/tasks/{tid}/stream-token", headers=b).status_code == 404

    # Expired stream token rejected with 401
    expired = create_stream_token("nonexistent-user", tid, ttl_seconds=-10)
    assert client.get(f"{API}/tasks/{tid}/events?token={expired}").status_code == 401
