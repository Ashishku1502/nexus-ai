import shutil
import subprocess
from pathlib import Path

import httpx
import pytest

from app import workspace as ws_mod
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
        lambda approval, ws, project=None: called.append((approval.id, ws)),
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
        lambda approval, ws, project=None: called.append((approval.task_id, approval.status, ws)),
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


def test_approval_skips_github_when_token_missing(client, monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("unexpected network call")))

    h = signup(client, "no-token@example.com")
    p = client.post(
        f"{API}/projects",
        headers=h,
        json={"name": "Demo", "workspace_name": "demo-app", "github_repository": "acme/demo", "test_command": "pytest -q"},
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
    assert "pr_url" not in r.json()["payload"]


def test_approval_skips_github_when_repo_missing(client, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_test_token")
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("unexpected network call")))

    h = signup(client, "no-repo@example.com")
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
    assert "pr_url" not in r.json()["payload"]


def test_approval_pushes_branch_and_opens_pr_mocked(client, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_secret_123")

    pushed = []
    orig_run_git = ws_mod._run_git

    def fake_run_git(cwd, *args, input_text=None):
        if "clone" in args:  # no network: stand in for the remote base branch
            shutil.copytree(resolve_workspace("demo-app"), cwd, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
            orig_run_git(cwd, "init")
            orig_run_git(cwd, "add", "-A")
            orig_run_git(cwd, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "base")
            return None
        if "push" in args:
            pushed.append((cwd, args))
            return None
        return orig_run_git(cwd, *args, input_text=input_text)

    monkeypatch.setattr(ws_mod, "_run_git", fake_run_git)

    pr_requests = []

    def fake_post(url, headers=None, json=None, timeout=None):
        pr_requests.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        req = httpx.Request("POST", url)
        return httpx.Response(201, request=req, json={"html_url": "https://github.com/acme/demo/pull/42"})

    monkeypatch.setattr(httpx, "post", fake_post)

    h = signup(client, "pr-test@example.com")
    p = client.post(
        f"{API}/projects",
        headers=h,
        json={
            "name": "Demo",
            "workspace_name": "demo-app",
            "github_repository": "acme/demo",
            "default_branch": "develop",
            "test_command": "pytest -q",
        },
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
    assert r.json()["payload"]["pr_url"] == "https://github.com/acme/demo/pull/42"

    assert len(pushed) == 1
    push_args = pushed[0][1]
    assert "https://github.com/acme/demo.git" in push_args
    assert f"HEAD:refs/heads/nexus/{tid}" in push_args
    assert all("ghp_secret_123" not in arg for arg in push_args)

    assert len(pr_requests) == 1
    assert pr_requests[0]["url"] == "https://api.github.com/repos/acme/demo/pulls"
    assert pr_requests[0]["headers"]["Authorization"] == "Bearer ghp_secret_123"
    assert pr_requests[0]["json"]["head"] == f"nexus/{tid}"
    assert pr_requests[0]["json"]["base"] == "develop"

    persisted = client.get(f"{API}/tasks/{tid}", headers=h).json()["approvals"][0]
    assert persisted["payload"]["pr_url"] == "https://github.com/acme/demo/pull/42"
