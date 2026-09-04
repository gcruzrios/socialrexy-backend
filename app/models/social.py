import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import MetaConnectionStatus


class SocialConnection(TenantMixin, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    Generalized OAuth connection to an external provider (Meta today,
    could be extended). Maps to `MetaConnection` in §6 of the spec.
    Tokens are AES-256 encrypted at rest by the service layer before being
    written here (see app/services/encryption.py) -- never stored plaintext,
    never returned to the frontend.
    """

    __tablename__ = "social_connections"

    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    external_user_id: Mapped[str] = mapped_column(String(255), nullable=False)
    encrypted_access_token: Mapped[str | None] = mapped_column(String(4096), nullable=True)
    encrypted_refresh_context: Mapped[str | None] = mapped_column(String(4096), nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scopes: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    status: Mapped[MetaConnectionStatus] = mapped_column(
        String(32), nullable=False, default=MetaConnectionStatus.ACTIVE
    )


class SocialAccount(TenantMixin, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "social_accounts"

    connection_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("social_connections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("clients.id", ondelete="SET NULL"), nullable=True, index=True
    )
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    external_account_id: Mapped[str] = mapped_column(String(255), nullable=False)
    # Per-Page (Page/IG account) access token from GET /me/accounts. AES-256
    # encrypted at rest by app/services/encryption.py before write, same as
    # SocialConnection.encrypted_access_token -- never returned to the
    # frontend. Nullable: a Page the user administers may not grant a token.
    encrypted_access_token: Mapped[str | None] = mapped_column(String(4096), nullable=True)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    account_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    profile_image_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    metadata_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class WordPressSite(TenantMixin, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "wordpress_sites"

    client_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("clients.id", ondelete="SET NULL"), nullable=True, index=True
    )
    site_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    auth_type: Mapped[str] = mapped_column(String(32), nullable=False, default="application_password")
    encrypted_credentials: Mapped[str | None] = mapped_column(String(4096), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
