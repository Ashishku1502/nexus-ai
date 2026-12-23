from datetime import datetime, timezone
from .agents.llm import get_llm
from .config import get_settings
from .db import SessionLocal
from .models import AgentRun, Approval, AuditLog, Project, Task, TaskEvent
from .orchestrator import ORDER, build_graph
from .sandbox import get_sandbox
from .workspace import resolve_workspace, select_context


def _now():
    return datetime.now(timezone.utc)


class Recorder:
    def __init__(self, task_id: str):
        self.task_id = task_id

    def emit(self, event: str, data: dict) -> None:
        with SessionLocal() as db:
            db.add(TaskEvent(task_id=self.task_id, event=event, data=data))
            db.commit()

    def start_agent(self, name: str) -> str:
        with SessionLocal() as db:
            run = AgentRun(task_id=self.task_id, agent_name=name, status="running", started_at=_now())
            db.add(run)
            db.commit()
            run_id = run.id
        self.emit("agent.started", {"agent": name})
        return run_id

    def finish_agent(self, run_id: str, status: str, output=None, error=None) -> None:
        with SessionLocal() as db:
            run = db.get(AgentRun, run_id)
            run.status, run.output, run.error, run.finished_at = status, output, error, _now()
            db.commit()


def run_task(task_id: str) -> None:
    s, rec = get_settings(), Recorder(task_id)
    with SessionLocal() as db:
        task = db.get(Task, task_id)
        project = db.get(Project, task.project_id) if task else None
        if not task or not project:
            return
        enabled = [a for a in ORDER if a in task.enabled_agents]
        task.status, task.execution_plan = "running", enabled
        db.commit()
        desc, test_cmd, ws_name = task.description, project.test_command, project.workspace_name
    rec.emit("task.plan", {"agents": enabled})

    status, result, error = "failed", None, None
    try:
        workspace = resolve_workspace(ws_name)
        graph = build_graph(rec, get_llm(), get_sandbox(), s.max_agent_iterations)
        final = graph.invoke(
            {"task": desc, "enabled": enabled, "workspace": str(workspace), "test_command": test_cmd,
             "repo_context": select_context(workspace, desc), "outputs": {}, "iteration": 0},
            {"recursion_limit": 40},
        )
        result, error = final.get("result"), final.get("error")
        if not error:
            status = "awaiting_approval" if result and result["requires_approval"] else "completed"
    except Exception as e:
        error = f"{type(e).__name__}: {str(e)[:300]}"

    with SessionLocal() as db:
        task = db.get(Task, task_id)
        task.status, task.result, task.error = status, result, error
        if status == "awaiting_approval":
            db.add(Approval(task_id=task_id, requested_by=task.created_by, action_type="create_pull_request",
                            payload={"diff": result["diff"], "files_changed": result["files_changed"],
                                     "test": result["test"], "recommendation": result["effective_recommendation"]}))
        db.add(AuditLog(organization_id=task.organization_id, task_id=task_id, action=f"task.{status}",
                        meta={"error": error}))
        db.commit()
    rec.emit("task.status", {"status": status, "error": error})
