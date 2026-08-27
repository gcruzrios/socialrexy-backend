import uuid
from datetime import date

from sqlalchemy import Date, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class AnalyticsSnapshot(TenantMixin, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    Stores a point-in-time snapshot of provider metrics rather than querying
    providers live on every dashboard request (§17). `metrics` holds the
    flexible metric bag (impressions, reach, likes, ...); see
    app/schemas/analytics.py for the documented shape.
    """

    __tablename__ = "analytics_snapshots"

    social_account_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("social_accounts.id", ondelete="CASCADE"), nullable=True, index=True
    )
    content_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("content_items.id", ondelete="CASCADE"), nullable=True, index=True
    )
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
