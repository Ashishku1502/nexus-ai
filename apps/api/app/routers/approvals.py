from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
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
    approval.status = "approved" if body.decision == "approve" else "rejected"
    approval.approved_by, approval.comment = user.id, body.comment
    approval.decided_at = datetime.now(timezone.utc)
    task.status = approval.status
    db.add(AuditLog(organization_id=task.organization_id, actor_id=user.id, task_id=task.id,
                    action=f"approval.{approval.status}", meta={"approval_id": approval.id}))
    db.commit()
    if body.decision == "approve":
        project = db.get(Project, task.project_id)
        repo_dir = create_branch_and_patch(approval, project.workspace_name)
        pr_url = push_branch_and_create_pr(repo_dir, approval, project)
        if pr_url:
            approval.payload = {**(approval.payload or {}), "pr_url": pr_url}
            db.commit()
            db.refresh(approval)
    return approval
