"""Safe repository access: path confinement, secret exclusion, context selection."""
import re
from pathlib import Path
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
