import uuid
from datetime import datetime

from app.schemas.common import ORMModel


class CalendarEntryOut(ORMModel):
    content_id: uuid.UUID
    client_id: uuid.UUID
    channel: str
    format: str
    status: str
    scheduled_at: datetime | None
    timezone: str
    caption: str | None
    publication_job_id: uuid.UUID | None
    publication_status: str | None
