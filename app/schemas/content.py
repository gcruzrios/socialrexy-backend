import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class ContentGenerateRequest(BaseModel):
    """Mirrors the Social Content Engine input shape from §10 of the spec."""

    client_id: uuid.UUID
    campaign_id: uuid.UUID | None = None
    business: str
    location: str | None = None
    audience: str | None = None
    campaign_goal: str | None = None
    promotion: str | None = None
    channels: list[str] = Field(default_factory=lambda: ["instagram", "facebook"])
    formats: list[str] = Field(default_factory=lambda: ["post"])
    pillar: str | None = None


class ContentVariantOut(ORMModel):
    id: uuid.UUID
    ai_provider: str
    model_name: str
    prompt_template: str
    prompt_template_version: str
    generated_payload: dict
    input_tokens: int
    output_tokens: int
    created_at: datetime


class ContentItemOut(ORMModel):
    id: uuid.UUID
    client_id: uuid.UUID
    campaign_id: uuid.UUID | None
    pillar: str | None
    status: str
    channel: str
    format: str
    hook: str | None
    caption: str | None
    cta: str | None
    hashtags: list
    visual_brief: str | None
    reel_script: str | None
    story_sequence: list
    safety_flags: list
    scheduled_at: datetime | None
    timezone: str
    created_at: datetime
    updated_at: datetime


class ContentItemUpdate(BaseModel):
    hook: str | None = None
    caption: str | None = None
    cta: str | None = None
    hashtags: list[str] | None = None
    visual_brief: str | None = None
    reel_script: str | None = None
    story_sequence: list[str] | None = None


class ContentScheduleRequest(BaseModel):
    scheduled_at: datetime
    timezone: str = "America/Costa_Rica"
    social_account_id: uuid.UUID | None = None
    wordpress_site_id: uuid.UUID | None = None


class ContentApproveRequest(BaseModel):
    comment: str | None = None
