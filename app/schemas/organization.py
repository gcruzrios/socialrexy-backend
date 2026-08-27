import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class OrganizationOut(ORMModel):
    id: uuid.UUID
    name: str
    slug: str
    timezone: str
    is_active: bool
    created_at: datetime


class MyOrganizationOut(OrganizationOut):
    role: str


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    timezone: str = "America/Costa_Rica"


class MemberInviteRequest(BaseModel):
    email: str
    role: str = Field(description="OWNER | ADMIN | EDITOR | APPROVER | VIEWER")


class MemberOut(ORMModel):
    id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str | None
    role: str
    status: str
