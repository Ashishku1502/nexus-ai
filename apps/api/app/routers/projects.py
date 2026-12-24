from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import DECIDER_ROLES, get_current_user, org_roles
from ..models import AuditLog, Project, User
from ..sandbox import parse_test_command
from ..schemas import AuditLogOut, ProjectIn, ProjectOut, ProjectPatch
from ..workspace import _normalize_github_repo, resolve_workspace

router = APIRouter(tags=["projects"])


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    orgs = list(org_roles(db, user))
    return db.scalars(select(Project).where(Project.organization_id.in_(orgs))).all()


@router.get("/audit-logs", response_model=list[AuditLogOut])
def list_audit_logs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    orgs = list(org_roles(db, user))
    return db.scalars(
        select(AuditLog)
        .where(AuditLog.organization_id.in_(orgs))
        .order_by(AuditLog.created_at.desc())
        .limit(50)
    ).all()


@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    roles = org_roles(db, user)
    org_id = body.organization_id or next(iter(roles), None)
    if org_id not in roles or roles[org_id] not in DECIDER_ROLES:
        raise HTTPException(403, "Not allowed in this organization")
    try:
        resolve_workspace(body.workspace_name)
        repo_normalized = None
        if body.github_repository and body.github_repository.strip():
            repo_normalized = _normalize_github_repo(body.github_repository)
        if body.test_command:
            parse_test_command(body.test_command)
    except ValueError as e:
        raise HTTPException(400, str(e))
    p = Project(organization_id=org_id, name=body.name, workspace_name=body.workspace_name,
                github_repository=repo_normalized,
                default_branch=(body.default_branch or "main").strip() or "main",
                test_command=body.test_command)
    db.add(p)
    db.add(AuditLog(organization_id=org_id, actor_id=user.id, action="project.created", meta={"name": body.name}))
    db.commit()
    db.refresh(p)
    return p


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def update_project(project_id: str, body: ProjectPatch, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    p = db.get(Project, project_id)
    roles = org_roles(db, user)
    if not p or p.organization_id not in roles:
        raise HTTPException(404, "Project not found")
    if roles[p.organization_id] not in DECIDER_ROLES:
        raise HTTPException(403, "Not allowed in this organization")
    try:
        if body.github_repository is not None:
            repo = body.github_repository.strip()
            p.github_repository = _normalize_github_repo(repo) if repo else None
        if body.default_branch is not None:
            branch = body.default_branch.strip()
            if not branch:
                raise ValueError("default_branch cannot be empty")
            p.default_branch = branch
        if body.test_command is not None:
            cmd = body.test_command.strip()
            if cmd:
                parse_test_command(cmd)
            p.test_command = cmd or None
    except ValueError as e:
        raise HTTPException(400, str(e))
    db.add(AuditLog(organization_id=p.organization_id, actor_id=user.id, action="project.updated",
                    meta={"project_id": p.id}))
    db.commit()
    db.refresh(p)
    return p
