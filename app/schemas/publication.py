import uuid
from datetime import datetime

from app.schemas.common import ORMModel


class PublicationJobOut(ORMModel):
    id: uuid.UUID
    content_id: uuid.UUID
    social_account_id: uuid.UUID | None
    wordpress_site_id: uuid.UUID | None
    scheduled_at: datetime
    timezone: str
    status: str
    attempt_count: int
    next_retry_at: datetime | None
    external_id: str | None
    error_code: str | None
    error_message: str | None
