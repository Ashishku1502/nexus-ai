import subprocess
from pathlib import Path

import pytest

from app.agents.llm import _demo_diff
from app.models import Approval
from app.workspace import create_branch_and_patch, resolve_workspace
from conftest import signup

API = "/api/v1"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


def test_create_branch_and_patch_applies_and_commits():
    orig = resolve_workspace("demo-app")
    orig_auth = (orig / "auth.py").read_text(encoding="utf-8")

    approval = Approval(
        task_id="task-123",
        requested_by="user-1",
        action_type="create_pull_request",
        status="approved",
        payload={"diff": _demo_diff()},
    )

    patched_dir = create_branch_and_patch(approval, "demo-app")
    assert patched_dir != orig
    assert (orig / "auth.py").read_text(encoding="utf-8") == orig_auth
    assert "hmac.compare_digest" in (patched_dir / "auth.py").read_text(encoding="utf-8")
    assert _git(patched_dir, "rev-parse", "--abbrev-ref", "HEAD") == "nexus/task-123"
    assert _git(patched_dir, "status", "--porcelain") == ""
    assert "task-123" in _git(patched_dir, "log", "-1", "--pretty=%s")
    assert _git(patched_dir, "remote") == ""


def test_create_branch_and_patch_requires_approved():
    approval = Approval(
        task_id="task-pending",
        requested_by="user-1",
        action_type="create_pull_request",
        status="pending",
        payload={"diff": _demo_diff()},
    )
    with pytest.raises(ValueError, match="approved"):
        create_branch_and_patch(approval, "demo-app")


def test_decision_reject_does_not_trigger_patch(client, monkeypatch):
    called = []
    monkeypatch.setattr(
        "app.routers.approvals.create_branch_and_patch",
        lambda approval, ws: called.append((approval.id, ws)),
    )
    h = signup(client, "reject-test@example.com")
    p = client.post(
        f"{API}/projects",
        headers=h,
        json={"name": "Demo", "workspace_name": "demo-app", "test_command": "pytest -q"},
    ).json()
    tid = client.post(
        f"{API}/projects/{p['id']}/tasks",
        headers=h,
        json={"description": "Investigate the login bug in auth"},
    ).json()["task_id"]
    appr = client.get(f"{API}/tasks/{tid}", headers=h).json()["approvals"][0]

    r = client.post(f"{API}/approvals/{appr['id']}/decision", headers=h, json={"decision": "reject"})
    assert r.status_code == 200
    assert r.json()["status"] == "rejected"
    assert called == []


def test_decision_approve_triggers_patch(client, monkeypatch):
    called = []
    monkeypatch.setattr(
        "app.routers.approvals.create_branch_and_patch",
        lambda approval, ws: called.append((approval.task_id, approval.status, ws)),
    )
    h = signup(client, "approve-test@example.com")
    p = client.post(
        f"{API}/projects",
        headers=h,
        json={"name": "Demo", "workspace_name": "demo-app", "test_command": "pytest -q"},
    ).json()
    tid = client.post(
        f"{API}/projects/{p['id']}/tasks",
        headers=h,
        json={"description": "Investigate the login bug in auth"},
    ).json()["task_id"]
    appr = client.get(f"{API}/tasks/{tid}", headers=h).json()["approvals"][0]

    r = client.post(f"{API}/approvals/{appr['id']}/decision", headers=h, json={"decision": "approve"})
    assert r.status_code == 200
    assert r.json()["status"] == "approved"
    assert called == [(tid, "approved", "demo-app")]
