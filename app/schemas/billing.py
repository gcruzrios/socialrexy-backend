from datetime import date, datetime

from pydantic import BaseModel

from app.schemas.common import ORMModel


class SubscriptionOut(ORMModel):
    plan: str
    status: str
    current_period_end: datetime | None


class UsageOut(ORMModel):
    period_start: date
    period_end: date
    ai_tokens_used: int
    ai_tokens_budget: int
    ai_tokens_percent_used: float
    publications_used: int
    video_processing_minutes_used: int


class CheckoutSessionRequest(BaseModel):
    plan: str


class CheckoutSessionOut(ORMModel):
    checkout_url: str
