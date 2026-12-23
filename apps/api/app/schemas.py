from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

ALL_AGENTS = ["repository", "investigator", "coding", "test", "security", "reviewer"]


class RegisterIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=150)

    @field_validator("email", mode="before")
    @classmethod
    def _strip_email(cls, v):
        return v.strip() if isinstance(v, str) else v


class LoginIn(BaseModel):
    email: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class OrgRoleOut(BaseModel):
    organization_id: str
    name: str
    role: str


class MeOut(BaseModel):
    id: str
    email: str
    full_name: str | None
    organizations: list[OrgRoleOut]


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    workspace_name: str = Field(min_length=1, max_length=200)
    github_repository: str | None = None
    default_branch: str = "main"
    test_command: str | None = Field(default=None, max_length=300)
    organization_id: str | None = None


class ProjectPatch(BaseModel):
    github_repository: str | None = None
    default_branch: str | None = Field(default=None, min_length=1, max_length=100)
    test_command: str | None = Field(default=None, max_length=300)


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    organization_id: str
    name: str
    workspace_name: str
    github_repository: str | None = None
    default_branch: str
    test_command: str | None


class TaskIn(BaseModel):
    description: str = Field(min_length=10, max_length=4000)
    execution_mode: Literal["propose_only"] = "propose_only"
    enabled_agents: list[Literal["repository", "investigator", "coding", "test", "security", "reviewer"]] = Field(
        default_factory=lambda: list(ALL_AGENTS)
    )


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str
    description: str
    status: str
    execution_mode: str
    execution_plan: list | None
    result: dict | None
    error: str | None
    created_at: datetime


class AgentRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    agent_name: str
    status: str
    output: dict | None
    error: dict | None
    started_at: datetime | None
    finished_at: datetime | None


class ApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    task_id: str
    action_type: str
    status: str
    payload: dict
    comment: str | None


class DecisionIn(BaseModel):
    decision: Literal["approve", "reject"]
    comment: str | None = Field(default=None, max_length=1000)


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    organization_id: str
    actor_id: str | None
    task_id: str | None
    action: str
    meta: dict | None
    created_at: datetime
