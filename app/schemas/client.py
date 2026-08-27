import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class ClientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    industry: str | None = None
    location: str | None = None
    timezone: str = "America/Costa_Rica"


class ClientUpdate(BaseModel):
    name: str | None = None
    industry: str | None = None
    location: str | None = None
    timezone: str | None = None
    status: str | None = None


class ClientOut(ORMModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    industry: str | None
    location: str | None
    timezone: str
    status: str
    created_at: datetime
    updated_at: datetime


class BrandProfileUpsert(BaseModel):
    business_description: str | None = None
    industry: str | None = None
    products: list[str] = []
    services: list[str] = []
    location: str | None = None
    audience: str | None = None
    tone: str | None = None
    prohibited_language: list[str] = []
    preferred_vocabulary: list[str] = []
    cta_rules: str | None = None
    emoji_rules: str | None = None
    hashtag_rules: str | None = None
    languages: list[str] = ["es"]
    examples_good: list[str] = []
    examples_bad: list[str] = []


class BrandProfileOut(ORMModel):
    id: uuid.UUID
    client_id: uuid.UUID
    business_description: str | None
    industry: str | None
    products: list
    services: list
    location: str | None
    audience: str | None
    tone: str | None
    prohibited_language: list
    preferred_vocabulary: list
    cta_rules: str | None
    emoji_rules: str | None
    hashtag_rules: str | None
    languages: list
    examples_good: list
    examples_bad: list
    updated_at: datetime


class ContentPillarTarget(BaseModel):
    pillar: str
    target_percentage: int = Field(ge=0, le=100)


class ContentPillarOut(ORMModel):
    id: uuid.UUID
    client_id: uuid.UUID
    pillar: str
    target_percentage: int
