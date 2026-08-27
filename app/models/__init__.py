"""
Importing this package registers every mapped class on Base.metadata, which
Alembic's autogenerate (see alembic/env.py) and `Base.metadata.create_all`
rely on. Keep every new model module imported here.
"""

from app.models.analytics import AnalyticsSnapshot
from app.models.audit import AuditLog, Notification
from app.models.billing import Subscription, UsageCounter
from app.models.campaign import Campaign
from app.models.client import BrandProfile, Client, ClientContentPillar
from app.models.content import Approval, ContentItem, ContentVariant
from app.models.media import MediaAsset
from app.models.oauth import DataDeletionRequest, OAuthState, WebhookEvent
from app.models.organization import Organization, OrganizationMember, Role
from app.models.publication import PublicationJob, PublicationResult
from app.models.social import SocialAccount, SocialConnection, WordPressSite
from app.models.user import User

__all__ = [
    "AnalyticsSnapshot",
    "AuditLog",
    "Notification",
    "Subscription",
    "UsageCounter",
    "Campaign",
    "BrandProfile",
    "Client",
    "ClientContentPillar",
    "Approval",
    "ContentItem",
    "ContentVariant",
    "MediaAsset",
    "DataDeletionRequest",
    "OAuthState",
    "WebhookEvent",
    "Organization",
    "OrganizationMember",
    "Role",
    "PublicationJob",
    "PublicationResult",
    "SocialAccount",
    "SocialConnection",
    "WordPressSite",
    "User",
]
