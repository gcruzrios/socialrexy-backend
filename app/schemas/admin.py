import uuid
from datetime import datetime

from app.schemas.common import ORMModel


class AdminOrganizationOut(ORMModel):
    id: uuid.UUID
    name: str
    slug: str
    is_active: bool
    created_at: datetime


class AdminUserOut(ORMModel):
    id: uuid.UUID
    email: str
    full_name: str | None
    is_active: bool
    is_superuser: bool
    created_at: datetime
