import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session
from .db import get_db
from .models import OrganizationMember, Task, User
from .security import decode_token

bearer = HTTPBearer(auto_error=False)
DECIDER_ROLES = {"owner", "admin", "developer"}


def user_from_token(db: Session, token: str | None) -> User:
    if not token:
        raise HTTPException(401, "Not authenticated")
    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid or expired token")
    user = db.get(User, payload.get("sub"))
    if not user:
        raise HTTPException(401, "Unknown user")
    return user


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> User:
    return user_from_token(db, creds.credentials if creds else None)


def org_roles(db: Session, user: User) -> dict[str, str]:
    rows = db.scalars(select(OrganizationMember).where(OrganizationMember.user_id == user.id)).all()
    return {r.organization_id: r.role for r in rows}


def task_for_user(db: Session, user: User, task_id: str) -> Task:
    """Tenant isolation: non-members get 404, never 403 (no existence leak)."""
    task = db.get(Task, task_id)
    if not task or task.organization_id not in org_roles(db, user):
        raise HTTPException(404, "Task not found")
    return task
