"""Evaluation runner for NEXUS AI.

Runs all tasks defined in evals/tasks.json against the real LangGraph pipeline,
applies each generated patch to an isolated temp copy, executes pytest in that
copy, and prints an honest Markdown pass/fail table.

Usage (from repo root or apps/api):
    PYTHONPATH=apps/api WORKSPACES_ROOT=workspaces LLM_PROVIDER=gemini GEMINI_API_KEY=... python evals/run_evals.py
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
API_DIR = ROOT / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

os.environ.setdefault("WORKSPACES_ROOT", str(ROOT / "workspaces"))

from app.agents.llm import get_llm  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.orchestrator import ORDER, build_graph  # noqa: E402
from app.sandbox import get_sandbox  # noqa: E402
from app.workspace import create_branch_and_patch, resolve_workspace, select_context  # noqa: E402


class NoOpRecorder:
    def emit(self, event: str, data: dict) -> None:
        pass

    def start_agent(self, name: str) -> str:
        return name

    def finish_agent(self, run_id: str, status: str, output=None, error=None) -> None:
        pass


def run_one(task: dict) -> dict:
    t0 = time.monotonic()
    tid = task["id"]
    ws_name = task["workspace"]
    desc = task["description"]
    test_cmd = task["test_command"]

    patch_ok = False
    tests_ok = False
    error = ""
    tmp_dir: Path | None = None

    try:
        workspace = resolve_workspace(ws_name)
        graph = build_graph(NoOpRecorder(), get_llm(), get_sandbox(), get_settings().max_agent_iterations)
        final = graph.invoke(
            {
                "task": desc,
                "enabled": ORDER,
                "workspace": str(workspace),
                "test_command": test_cmd,
                "repo_context": select_context(workspace, desc),
                "outputs": {},
                "iteration": 0,
            },
            {"recursion_limit": 40},
        )
        if final.get("error"):
            error = str(final["error"])[:80]
        else:
            diff = (final.get("result") or {}).get("diff") or ""
            if not diff.strip():
                error = "no diff generated"
            else:
                fake_approval = SimpleNamespace(task_id=tid, status="approved", payload={"diff": diff})
                tmp_dir = Path(tempfile.mkdtemp(prefix=f"nexus-eval-{tid}-"))
                repo_copy = create_branch_and_patch(fake_approval, ws_name, dest_dir=tmp_dir)
                patch_ok = True
                proc = subprocess.run(
                    [sys.executable, "-m", "pytest", "-q"],
                    cwd=repo_copy,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                tests_ok = proc.returncode == 0
                if not tests_ok:
                    last_line = (proc.stdout or proc.stderr or "").strip().splitlines()[-1:] or ["pytest failed"]
                    error = last_line[0][:80]
    except Exception as exc:
        error = f"{type(exc).__name__}: {str(exc)[:60]}"
    finally:
        if tmp_dir and tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)

    elapsed = round(time.monotonic() - t0, 1)
    return {
        "id": tid,
        "workspace": ws_name,
        "patch_ok": patch_ok,
        "tests_ok": tests_ok,
        "seconds": elapsed,
        "note": error or "ok",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run NEXUS AI evaluation suite")
    parser.add_argument("--provider", default=None, help="Override LLM_PROVIDER (e.g. gemini, mock, ollama)")
    parser.add_argument("--model", default=None, help="Override LLM_MODEL")
    parser.add_argument("--tasks", default=str(ROOT / "evals" / "tasks.json"), help="Path to tasks.json")
    args = parser.parse_args()

    if args.provider:
        os.environ["LLM_PROVIDER"] = args.provider
    if args.model:
        os.environ["LLM_MODEL"] = args.model
    get_settings.cache_clear()

    tasks = json.loads(Path(args.tasks).read_text(encoding="utf-8"))
    results = []
    for task in tasks:
        print(f"Running {task['id']} ({task['workspace']})...", flush=True)
        res = run_one(task)
        results.append(res)
        print(
            f"  -> patch={'PASS' if res['patch_ok'] else 'FAIL'} "
            f"tests={'PASS' if res['tests_ok'] else 'FAIL'} "
            f"({res['seconds']}s) {res['note']}",
            flush=True,
        )

    print("\n| Task | Workspace | Patch Applied | Tests Passed | Time (s) | Note |")
    print("|---|---|---|---|---:|---|")
    for r in results:
        print(
            f"| `{r['id']}` | `{r['workspace']}` | "
            f"{'PASS' if r['patch_ok'] else 'FAIL'} | "
            f"{'PASS' if r['tests_ok'] else 'FAIL'} | "
            f"{r['seconds']:.1f} | {r['note'].replace('|', '/')} |"
        )

    n = len(results)
    p_cnt = sum(1 for r in results if r["patch_ok"])
    t_cnt = sum(1 for r in results if r["tests_ok"])
    total_s = sum(r["seconds"] for r in results)
    avg_s = total_s / n if n else 0.0
    print(f"\nSummary: {p_cnt}/{n} patches applied, {t_cnt}/{n} passed tests, total {total_s:.1f}s (avg {avg_s:.1f}s/task)")


if __name__ == "__main__":
    main()
