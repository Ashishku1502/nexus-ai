import json
import time
import jwt
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import SessionLocal, get_db
from ..deps import DECIDER_ROLES, bearer, get_current_user, org_roles, task_for_user, user_from_token
from ..models import AgentRun, Approval, AuditLog, Project, Task, TaskEvent, User
from ..runner import run_task
from ..schemas import AgentRunOut, ApprovalOut, TaskIn, TaskOut
from ..security import create_stream_token, decode_stream_token

router = APIRouter(tags=["tasks"])
TERMINAL = {"awaiting_approval", "approved", "rejected", "completed", "failed"}


@router.post("/projects/{project_id}/tasks", status_code=202)
def create_task(project_id: str, body: TaskIn, bg: BackgroundTasks,
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    roles = org_roles(db, user)
    if not project or project.organization_id not in roles:
        raise HTTPException(404, "Project not found")
    if roles[project.organization_id] not in DECIDER_ROLES:
        raise HTTPException(403, "Viewers cannot create tasks")
    task = Task(organization_id=project.organization_id, project_id=project.id, created_by=user.id,
                description=body.description, execution_mode=body.execution_mode,
                enabled_agents=list(body.enabled_agents), status="pending")
    db.add(task)
    db.flush()
    db.add(AuditLog(organization_id=task.organization_id, actor_id=user.id, task_id=task.id, action="task.created"))
    db.commit()
    bg.add_task(run_task, task.id)  # Phase 5: replace with Celery/SQS worker
    return {"task_id": task.id, "status": "pending", "execution_mode": task.execution_mode,
            "message": "Task accepted for processing"}


@router.get("/tasks", response_model=list[TaskOut])
def list_tasks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    orgs = list(org_roles(db, user))
    return db.scalars(select(Task).where(Task.organization_id.in_(orgs)).order_by(Task.created_at.desc()).limit(50)).all()


@router.get("/tasks/{task_id}")
def get_task(task_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = task_for_user(db, user, task_id)
    approvals = db.scalars(select(Approval).where(Approval.task_id == task_id)).all()
    return {"task": TaskOut.model_validate(task),
            "approvals": [ApprovalOut.model_validate(a) for a in approvals]}


@router.get("/tasks/{task_id}/agents", response_model=list[AgentRunOut])
def task_agents(task_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task_for_user(db, user, task_id)
    return db.scalars(select(AgentRun).where(AgentRun.task_id == task_id).order_by(AgentRun.started_at)).all()


@router.post("/tasks/{task_id}/stream-token")
def issue_stream_token(task_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task_for_user(db, user, task_id)
    ttl = 60
    return {"stream_token": create_stream_token(user.id, task_id, ttl_seconds=ttl), "expires_in": ttl}


@router.get("/tasks/{task_id}/events")
def task_events(task_id: str, token: str | None = None, creds=Depends(bearer), db: Session = Depends(get_db)):
    """Server-Sent Events. Accepts Authorization Bearer header or a short-lived task-scoped ?token=."""
    if creds:
        user = user_from_token(db, creds.credentials)
    elif token:
        try:
            payload = decode_stream_token(token, task_id)
        except jwt.PyJWTError:
            raise HTTPException(401, "Invalid or expired stream token")
        user = db.get(User, payload.get("sub"))
        if not user:
            raise HTTPException(401, "Invalid stream token")
    else:
        raise HTTPException(401, "Missing token")
    task_for_user(db, user, task_id)

    def stream():
        last, deadline = 0, time.monotonic() + 900
        while time.monotonic() < deadline:
            with SessionLocal() as s:
                evs = s.scalars(select(TaskEvent).where(TaskEvent.task_id == task_id, TaskEvent.id > last)
                                .order_by(TaskEvent.id)).all()
                task_row = s.get(Task, task_id)
                status = task_row.status if task_row else "failed"
            for e in evs:
                last = e.id
                yield f"id: {e.id}\nevent: {e.event}\ndata: {json.dumps(e.data)}\n\n"
            if status in TERMINAL and not evs:
                yield "event: end\ndata: {}\n\n"
                return
            time.sleep(0.5)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
