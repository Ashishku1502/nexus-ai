import subprocess
from datetime import datetime, timezone
import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import DECIDER_ROLES, get_current_user, org_roles, task_for_user
from ..models import Approval, AuditLog, Project, Task, User
from ..schemas import ApprovalOut, DecisionIn
from ..workspace import create_branch_and_patch, push_branch_and_create_pr

router = APIRouter(tags=["approvals"])


@router.post("/approvals/{approval_id}/decision", response_model=ApprovalOut)
def decide(approval_id: str, body: DecisionIn, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    approval = db.get(Approval, approval_id)
    if not approval:
        raise HTTPException(404, "Approval not found")
    task = task_for_user(db, user, approval.task_id)  # 404 for other tenants
    if org_roles(db, user)[task.organization_id] not in DECIDER_ROLES:
        raise HTTPException(403, "Insufficient role")
    if approval.status != "pending":
        raise HTTPException(409, "Already decided")
    new_status = "approved" if body.decision == "approve" else "rejected"
    # Atomic claim: two concurrent decisions cannot both win.
    claimed = db.execute(update(Approval).where(Approval.id == approval_id, Approval.status == "pending")
                         .values(status=new_status, approved_by=user.id, comment=body.comment,
                                 decided_at=datetime.now(timezone.utc)))
    if claimed.rowcount != 1:
        raise HTTPException(409, "Already decided")
    task.status = new_status
    db.commit()
    db.refresh(approval)

    if new_status == "approved":
        project = db.get(Project, task.project_id)
        try:
            repo_dir = create_branch_and_patch(approval, project.workspace_name, project=project)
            pr_url = push_branch_and_create_pr(repo_dir, approval, project)
        except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError, httpx.HTTPError) as exc:
            # Reopen the approval so the reviewer can fix the cause and retry.
            approval.status, task.status = "pending", "awaiting_approval"
            approval.approved_by = approval.decided_at = approval.comment = None
            db.add(AuditLog(organization_id=task.organization_id, actor_id=user.id, task_id=task.id,
                            action="approval.apply_failed", meta={"error": type(exc).__name__}))
            db.commit()
            raise HTTPException(502, f"Could not apply patch or open PR ({type(exc).__name__}). "
                                     "The approval is still pending.")
        if pr_url:
            approval.payload = {**(approval.payload or {}), "pr_url": pr_url}

    db.add(AuditLog(organization_id=task.organization_id, actor_id=user.id, task_id=task.id,
                    action=f"approval.{new_status}", meta={"approval_id": approval.id}))
    db.commit()
    db.refresh(approval)
    return approval
