"""Safe repository access: path confinement, secret exclusion, context selection."""
import base64
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
import httpx
from .config import get_settings

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next", ".idea"}
SECRET_NAME = re.compile(r"(^\.env|\.pem$|\.key$|^id_rsa|secret|credentials)", re.I)
CODE_EXT = {".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java", ".rb", ".php", ".cs",
            ".json", ".yml", ".yaml", ".toml", ".md", ".sql", ".sh"}
MAX_FILE_BYTES = 100_000
MAX_CONTEXT_FILES = 8
MAX_CONTEXT_CHARS = 12_000


def resolve_workspace(name: str) -> Path:
    root = Path(get_settings().workspaces_root).resolve()
    p = (root / name).resolve()
    if root not in p.parents or not p.is_dir():
        raise ValueError("workspace not found or outside workspaces root")
    return p


def _eligible(path: Path) -> bool:
    return (path.is_file() and path.suffix in CODE_EXT and not SECRET_NAME.search(path.name)
            and path.stat().st_size <= MAX_FILE_BYTES)


def list_files(root: Path, limit: int = 2000) -> list[str]:
    out: list[str] = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if _eligible(p):
            out.append(rel.as_posix())
            if len(out) >= limit:
                break
    return out


def _read(root: Path, rel: str) -> str | None:
    raw = (root / rel).read_bytes()
    if b"\x00" in raw:
        return None
    return raw.decode("utf-8", errors="replace")[:MAX_CONTEXT_CHARS]


def select_context(root: Path, task_description: str) -> dict:
    tree = list_files(root)
    tokens = {t for t in re.findall(r"[a-zA-Z_]{4,}", task_description.lower())}
    scored = []
    for rel in tree:
        content = _read(root, rel)
        if content is None:
            continue
        hay = (rel + " " + content).lower()
        score = sum(1 for t in tokens if t in hay)
        scored.append((score, rel, content))
    scored.sort(key=lambda x: (-x[0], x[1]))
    picked = scored[:MAX_CONTEXT_FILES]
    return {"tree": tree, "files": {rel: content for _, rel, content in picked}}


def _run_git(cwd: Path, *args: str, input_text: str | None = None) -> None:
    subprocess.run(
        ["git", *args],
        cwd=cwd,
        input=input_text,
        text=True,
        check=True,
        capture_output=True,
    )


def create_branch_and_patch(approval, workspace_name: str, dest_dir: Path | None = None) -> Path:
    """Apply an approved Approval's diff to a copy of the workspace on branch nexus/<task_id>."""
    if getattr(approval, "status", None) != "approved":
        raise ValueError("Approval must be approved before applying patch")
    diff = (getattr(approval, "payload", None) or {}).get("diff") or ""
    if not diff.strip():
        raise ValueError("Approval payload contains no diff")

    src = resolve_workspace(workspace_name)
    dst = Path(dest_dir) if dest_dir else Path(tempfile.mkdtemp(prefix=f"nexus-{approval.task_id}-"))
    shutil.copytree(
        src,
        dst,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".venv", "node_modules"),
    )

    if not (dst / ".git").exists():
        _run_git(dst, "init")
        _run_git(dst, "add", "-A")
        _run_git(
            dst,
            "-c", "user.name=NEXUS Bot",
            "-c", "user.email=nexus@local",
            "commit", "-m", "Initial workspace snapshot",
        )

    branch = f"nexus/{approval.task_id}"
    _run_git(dst, "checkout", "-B", branch)
    patch_text = diff if diff.endswith("\n") else diff + "\n"
    _run_git(dst, "apply", "--ignore-whitespace", "--whitespace=nowarn", "-", input_text=patch_text)
    _run_git(dst, "add", "-A")
    _run_git(
        dst,
        "-c", "user.name=NEXUS Bot",
        "-c", "user.email=nexus@local",
        "commit", "-m", f"nexus: apply approved patch for task {approval.task_id}",
    )
    return dst


def _normalize_github_repo(repo: str) -> str:
    cleaned = repo.strip().rstrip("/")
    for prefix in ("https://github.com/", "http://github.com/"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix):]
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]
    parts = cleaned.split("/")
    if len(parts) != 2 or not all(parts):
        raise ValueError(f"Invalid GitHub repository format: {repo}")
    return cleaned


def push_branch_and_create_pr(repo_dir: Path, approval, project) -> str | None:
    """Push nexus/<task_id> to GitHub and open a PR; skip if token or repo is missing."""
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    raw_repo = (getattr(project, "github_repository", None) or "").strip()
    if not token or not raw_repo:
        return None

    repo = _normalize_github_repo(raw_repo)
    branch = f"nexus/{approval.task_id}"
    remote_url = f"https://github.com/{repo}.git"
    basic = base64.b64encode(f"x-access-token:{token}".encode("utf-8")).decode("ascii")
    try:
        _run_git(
            repo_dir,
            "-c", f"http.https://github.com/.extraheader=AUTHORIZATION: basic {basic}",
            "push", remote_url, f"HEAD:refs/heads/{branch}",
        )
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"git push to {repo} failed with exit code {exc.returncode}") from None

    base_branch = getattr(project, "default_branch", None) or "main"
    r = httpx.post(
        f"https://api.github.com/repos/{repo}/pulls",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        json={
            "title": f"NEXUS: patch for task {approval.task_id}",
            "head": branch,
            "base": base_branch,
            "body": f"Automated patch from NEXUS approval `{approval.id}` for task `{approval.task_id}`.",
        },
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["html_url"]
