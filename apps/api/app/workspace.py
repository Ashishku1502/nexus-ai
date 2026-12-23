"""Safe repository access: path confinement, secret exclusion, context selection."""
import ast
import base64
from collections import Counter
import math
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
CHUNK_LINES = 60
MAX_CHUNKS_PER_FILE = 3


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


def _chunk_lines(lines: list[str], start_line: int = 1) -> list[tuple[int, int, str]]:
    chunks: list[tuple[int, int, str]] = []
    for i in range(0, len(lines), CHUNK_LINES):
        block = lines[i:i + CHUNK_LINES]
        text = "\n".join(block).strip("\n")
        if text.strip():
            chunks.append((start_line + i, start_line + i + len(block) - 1, text))
    return chunks


def _chunk_python(content: str) -> list[tuple[int, int, str]]:
    lines = content.splitlines()
    if not lines:
        return []
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return _chunk_lines(lines)

    chunks: list[tuple[int, int, str]] = []
    cursor = 1
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            decs = [d.lineno for d in getattr(node, "decorator_list", [])]
            start = min(decs + [node.lineno])
            end = getattr(node, "end_lineno", None) or node.lineno
            if start > cursor:
                chunks.extend(_chunk_lines(lines[cursor - 1:start - 1], start_line=cursor))
            text = "\n".join(lines[start - 1:end]).strip("\n")
            if text.strip():
                chunks.append((start, end, text))
            cursor = end + 1
    if cursor <= len(lines):
        chunks.extend(_chunk_lines(lines[cursor - 1:], start_line=cursor))
    return chunks or _chunk_lines(lines)


def _chunk_file(rel: str, content: str) -> list[tuple[int, int, str]]:
    if rel.endswith(".py"):
        return _chunk_python(content)
    return _chunk_lines(content.splitlines())


def _tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for raw in re.findall(r"[a-zA-Z0-9_]+", text):
        low = raw.lower()
        tokens.append(low)
        camel = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", raw).lower()
        for part in camel.split("_"):
            if part and part != low:
                tokens.append(part)
    return tokens


def _bm25_scores(query_tokens: list[str], docs_tokens: list[list[str]], k1: float = 1.5, b: float = 0.75) -> list[float]:
    n_docs = len(docs_tokens)
    if n_docs == 0 or not query_tokens:
        return [0.0] * n_docs
    avgdl = sum(len(d) for d in docs_tokens) / n_docs or 1.0
    df: Counter[str] = Counter()
    doc_tfs: list[Counter[str]] = []
    for doc in docs_tokens:
        tf = Counter(doc)
        doc_tfs.append(tf)
        for term in tf:
            df[term] += 1

    unique_q = list(dict.fromkeys(query_tokens))
    scores: list[float] = []
    for doc, tf in zip(docs_tokens, doc_tfs):
        dl = len(doc)
        score = 0.0
        for term in unique_q:
            freq = tf.get(term, 0)
            if not freq:
                continue
            n_df = df.get(term, 0)
            idf = math.log((n_docs - n_df + 0.5) / (n_df + 0.5) + 1.0)
            denom = freq + k1 * (1.0 - b + b * dl / avgdl)
            score += idf * (freq * (k1 + 1.0)) / denom
        scores.append(score)
    return scores


def select_context(root: Path, task_description: str) -> dict:
    tree = list_files(root)
    all_chunks: list[tuple[str, int, int, str]] = []
    for rel in tree:
        content = _read(root, rel)
        if content is None:
            continue
        for start, end, text in _chunk_file(rel, content):
            all_chunks.append((rel, start, end, text))

    q_tokens = _tokenize(task_description)
    docs_tokens = [_tokenize(f"{rel} {text}") for rel, _, _, text in all_chunks]
    scores = _bm25_scores(q_tokens, docs_tokens)

    by_file: dict[str, list[tuple[float, int, int, str]]] = {}
    for (rel, start, end, text), score in zip(all_chunks, scores):
        by_file.setdefault(rel, []).append((score, start, end, text))

    ranked_files = sorted(
        by_file.items(),
        key=lambda item: (-max(c[0] for c in item[1]), item[0]),
    )[:MAX_CONTEXT_FILES]

    files: dict[str, str] = {}
    for rel, chunks in ranked_files:
        top_chunks = sorted(chunks, key=lambda c: (-c[0], c[1]))[:MAX_CHUNKS_PER_FILE]
        top_chunks.sort(key=lambda c: c[1])
        rendered = "\n\n".join(f"# {rel}:{start}-{end}\n{text}" for _, start, end, text in top_chunks)
        files[rel] = rendered[:MAX_CONTEXT_CHARS]
    return {"tree": tree, "files": files}


def _run_git(cwd: Path, *args: str, input_text: str | None = None) -> None:
    subprocess.run(
        ["git", *args],
        cwd=cwd,
        input=input_text,
        text=True,
        check=True,
        capture_output=True,
    )


def _auth_args(token: str) -> list[str]:
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode("ascii")
    return ["-c", f"http.https://github.com/.extraheader=AUTHORIZATION: basic {basic}"]


def create_branch_and_patch(approval, workspace_name: str, dest_dir: Path | None = None,
                            project=None) -> Path:
    """Apply an approved Approval's diff to a copy of the workspace on branch nexus/<task_id>."""
    if getattr(approval, "status", None) != "approved":
        raise ValueError("Approval must be approved before applying patch")
    diff = (getattr(approval, "payload", None) or {}).get("diff") or ""
    if not diff.strip():
        raise ValueError("Approval payload contains no diff")

    src = resolve_workspace(workspace_name)
    dst = Path(dest_dir) if dest_dir else Path(tempfile.mkdtemp(prefix=f"nexus-{approval.task_id}-"))
    token = (os.environ.get("GITHUB_TOKEN") or get_settings().github_token or "").strip()
    repo = (getattr(project, "github_repository", None) or "").strip()
    # A PR needs shared history with the base branch, so a workspace without .git is
    # patched on top of a fresh clone instead of a new, unrelated repository.
    if token and repo and not (src / ".git").exists():
        url = f"https://github.com/{_normalize_github_repo(repo)}.git"
        try:
            _run_git(dst, *_auth_args(token), "clone", "--depth", "1",
                     "--branch", project.default_branch or "main", url, ".")
        except subprocess.CalledProcessError as exc:  # never surface argv: it holds the token
            raise RuntimeError(f"git clone failed with exit code {exc.returncode}") from None
    else:
        shutil.copytree(
            src,
            dst,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns(
                "__pycache__", ".pytest_cache", ".venv", "node_modules", ".env*", "*.pem", "*.key", "id_rsa*"
            ),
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
    _run_git(dst, "apply", "--recount", "--ignore-whitespace", "--whitespace=nowarn", "-", input_text=patch_text)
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
    token = (os.environ.get("GITHUB_TOKEN") or get_settings().github_token or "").strip()
    raw_repo = (getattr(project, "github_repository", None) or "").strip()
    if not token or not raw_repo:
        return None

    repo = _normalize_github_repo(raw_repo)
    branch = f"nexus/{approval.task_id}"
    remote_url = f"https://github.com/{repo}.git"
    try:
        _run_git(
            repo_dir,
            *_auth_args(token),
            "push", "--force", remote_url, f"HEAD:refs/heads/{branch}",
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
