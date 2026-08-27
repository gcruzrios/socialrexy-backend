import uuid

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import ContentPillar


class Client(TenantMixin, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "clients"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    industry: Mapped[str | None] = mapped_column(String(255), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="America/Costa_Rica")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")


class BrandProfile(TenantMixin, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "brand_profiles"
    __table_args__ = (UniqueConstraint("client_id", name="uq_brand_profile_client"),)

    client_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    business_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    industry: Mapped[str | None] = mapped_column(String(255), nullable=True)
    products: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    services: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    audience: Mapped[str | None] = mapped_column(Text, nullable=True)
    tone: Mapped[str | None] = mapped_column(String(255), nullable=True)
    prohibited_language: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    preferred_vocabulary: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    cta_rules: Mapped[str | None] = mapped_column(Text, nullable=True)
    emoji_rules: Mapped[str | None] = mapped_column(Text, nullable=True)
    hashtag_rules: Mapped[str | None] = mapped_column(Text, nullable=True)
    languages: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    examples_good: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    examples_bad: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)


class ClientContentPillar(TenantMixin, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Per-client percentage targets for each content pillar (§12)."""

    __tablename__ = "content_pillars"
    __table_args__ = (UniqueConstraint("client_id", "pillar", name="uq_client_pillar"),)

    client_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    pillar: Mapped[ContentPillar] = mapped_column(String(32), nullable=False)
    target_percentage: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
