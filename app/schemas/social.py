import uuid
from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import ORMModel


class MetaConnectStart(ORMModel):
    """Where the frontend should redirect the user to begin Meta OAuth."""

    authorize_url: str
    state: str


class MetaConnectionHealthOut(ORMModel):
    id: uuid.UUID
    provider: str
    status: str
    token_expires_at: datetime | None
    last_refreshed_at: datetime | None


class MetaPageOut(ORMModel):
    """A Facebook Page discovered during the OAuth callback. No token."""

    external_page_id: str
    name: str
    category: str | None = None
    picture_url: str | None = None
    has_linked_instagram: bool = False
    instagram_account_id: str | None = None
    instagram_username: str | None = None


class MetaCallbackResult(ORMModel):
    """Summary returned by GET /meta/callback when no frontend redirect is set."""

    connection_id: uuid.UUID
    external_user_id: str
    external_user_name: str | None = None
    scopes: list[str]
    token_expires_at: datetime | None = None
    pages: list[MetaPageOut]


class SocialAccountOut(ORMModel):
    id: uuid.UUID
    connection_id: uuid.UUID
    client_id: uuid.UUID | None
    platform: str
    external_account_id: str
    name: str | None
    username: str | None
    account_type: str | None
    profile_image_url: str | None
    status: str


class WordPressConnectRequest(BaseModel):
    client_id: uuid.UUID | None = None
    site_url: str
    auth_type: str = "application_password"
    username: str
    application_password: str


class WordPressSiteOut(ORMModel):
    id: uuid.UUID
    client_id: uuid.UUID | None
    site_url: str
    auth_type: str
    status: str
    last_checked_at: datetime | None


class WordPressTestResult(ORMModel):
    ok: bool
    detail: str
