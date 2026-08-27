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
