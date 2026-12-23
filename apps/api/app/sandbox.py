"""Isolated test execution. Never runs repository code in the API process."""
import shlex
import shutil
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass, asdict
from pathlib import Path
from .config import get_settings

ALLOWED_PREFIXES = [["pytest"], ["python", "-m", "pytest"], ["npm", "test"], ["npm", "run", "test"],
                    ["pnpm", "test"], ["go", "test"], ["cargo", "test"]]
FORBIDDEN_CHARS = set(";|&$`><\n\\")


def parse_test_command(cmd: str) -> list[str]:
    if any(c in FORBIDDEN_CHARS for c in cmd):
        raise ValueError("test command contains forbidden characters")
    parts = shlex.split(cmd)
    if not any(parts[: len(p)] == p for p in ALLOWED_PREFIXES):
        raise ValueError("test command is not on the allowlist")
    return parts


@dataclass
class SandboxResult:
    status: str  # passed | failed | not_run | error | timeout
    exit_code: int | None = None
    output: str = ""
    duration_ms: int = 0
    reason: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


class DisabledSandbox:
    def run_tests(self, workspace: Path, diff: str, command: list[str]) -> SandboxResult:
        return SandboxResult(status="not_run", reason="sandbox disabled (SANDBOX_MODE=disabled)")


class DockerSandbox:
    """Copies the repo, applies the patch and runs the allowlisted command in a locked-down container."""

    def run_tests(self, workspace: Path, diff: str, command: list[str]) -> SandboxResult:
        s = get_settings()
        name = f"nexus-{uuid.uuid4().hex[:12]}"
        t0 = time.monotonic()
        with tempfile.TemporaryDirectory() as tmp:
            repo, patch = Path(tmp) / "repo", Path(tmp) / "patch"
            shutil.copytree(workspace, repo, ignore=shutil.ignore_patterns(".git", "node_modules", ".env*"))
            patch.mkdir()
            (patch / "change.diff").write_text(diff if diff.endswith("\n") else diff + "\n")
            # The container runs as uid 1000: every directory and file must be writable, not just the root.
            for path in [repo, *repo.rglob("*")]:
                if not path.is_symlink():
                    path.chmod(path.stat().st_mode | (0o777 if path.is_dir() else 0o666))
            docker = ["docker", "run", "--rm", "--name", name, "--network", "none",
                      "--memory", s.sandbox_memory, "--cpus", s.sandbox_cpus, "--pids-limit", "256",
                      "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                      "--user", "1000:1000", "--tmpfs", "/tmp",
                      "-v", f"{repo}:/work", "-v", f"{patch}:/patch:ro", "-w", "/work",
                      s.sandbox_image,
                      "sh", "-c", 'git apply --recount --ignore-whitespace --whitespace=nowarn /patch/change.diff && exec "$@"', "sh", *command]
            try:
                p = subprocess.run(docker, capture_output=True, text=True, timeout=s.sandbox_timeout_seconds)
            except subprocess.TimeoutExpired:
                subprocess.run(["docker", "rm", "-f", name], capture_output=True)
                return SandboxResult("timeout", None, "", int((time.monotonic() - t0) * 1000), "timed out")
            except FileNotFoundError:
                return SandboxResult("error", None, "", 0, "docker CLI not available")
        out = (p.stdout + p.stderr)[-4000:]
        status = "passed" if p.returncode == 0 else "failed"
        return SandboxResult(status, p.returncode, out, int((time.monotonic() - t0) * 1000))


def get_sandbox():
    return DockerSandbox() if get_settings().sandbox_mode == "docker" else DisabledSandbox()
