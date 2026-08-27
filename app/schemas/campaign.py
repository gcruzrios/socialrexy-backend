import uuid
from datetime import date, datetime

from pydantic import BaseModel

from app.schemas.common import ORMModel


class CampaignCreate(BaseModel):
    client_id: uuid.UUID
    name: str
    goal: str | None = None
    promotion: str | None = None
    channels: list[str] = []
    formats: list[str] = []
    start_date: date | None = None
    end_date: date | None = None


class CampaignUpdate(BaseModel):
    name: str | None = None
    goal: str | None = None
    promotion: str | None = None
    channels: list[str] | None = None
    formats: list[str] | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: str | None = None


class CampaignOut(ORMModel):
    id: uuid.UUID
    client_id: uuid.UUID
    name: str
    goal: str | None
    promotion: str | None
    channels: list
    formats: list
    start_date: date | None
    end_date: date | None
    status: str
    created_at: datetime
