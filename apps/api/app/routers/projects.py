from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import DECIDER_ROLES, get_current_user, org_roles
from ..models import AuditLog, Project, User
from ..sandbox import parse_test_command
from ..schemas import ProjectIn, ProjectOut
from ..workspace import resolve_workspace

router = APIRouter(tags=["projects"])


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    orgs = list(org_roles(db, user))
    return db.scalars(select(Project).where(Project.organization_id.in_(orgs))).all()


@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    roles = org_roles(db, user)
    org_id = body.organization_id or next(iter(roles), None)
    if org_id not in roles or roles[org_id] not in DECIDER_ROLES:
        raise HTTPException(403, "Not allowed in this organization")
    try:
        resolve_workspace(body.workspace_name)
        if body.test_command:
            parse_test_command(body.test_command)
    except ValueError as e:
        raise HTTPException(400, str(e))
    p = Project(organization_id=org_id, name=body.name, workspace_name=body.workspace_name,
                github_repository=body.github_repository, default_branch=body.default_branch,
                test_command=body.test_command)
    db.add(p)
    db.add(AuditLog(organization_id=org_id, actor_id=user.id, action="project.created", meta={"name": body.name}))
    db.commit()
    return p
