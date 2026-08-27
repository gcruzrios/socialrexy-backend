from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import PlanTier, SubscriptionStatus


class Subscription(TenantMixin, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "subscriptions"
    __table_args__ = (UniqueConstraint("organization_id", name="uq_subscription_org"),)

    plan: Mapped[PlanTier] = mapped_column(String(32), nullable=False, default=PlanTier.FREE)
    status: Mapped[SubscriptionStatus] = mapped_column(
        String(32), nullable=False, default=SubscriptionStatus.TRIALING
    )
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class UsageCounter(TenantMixin, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    Reserve-then-commit quota tracking (§19b). `ai_tokens_used`,
    `publications_used` and `video_processing_minutes_used` are incremented
    BEFORE the corresponding action executes, with rollback on failure --
    see app/services/plan_limits.py.
    """

    __tablename__ = "usage_counters"
    __table_args__ = (UniqueConstraint("organization_id", "period_start", name="uq_usage_org_period"),)

    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    ai_tokens_used: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    ai_tokens_budget: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    publications_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    video_processing_minutes_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
