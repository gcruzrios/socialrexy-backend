import uuid
from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import ORMModel


class MediaAssetCreate(BaseModel):
    """
    MVP-1 media library stores metadata for assets already uploaded to
    object storage/CDN by the client (the URL is passed in). Real
    presigned-upload issuance, video processing (§15) and malware scanning
    are AI-provider/infra-shaped work deferred past this iteration -- see
    app/services/media_service.py for the stub that will host that logic.
    """

    client_id: uuid.UUID | None = None
    media_type: str
    filename: str
    mime_type: str
    size_bytes: int = 0
    original_url: str
    width: int | None = None
    height: int | None = None
    duration_seconds: float | None = None


class MediaAssetOut(ORMModel):
    id: uuid.UUID
    client_id: uuid.UUID | None
    media_type: str
    filename: str
    mime_type: str
    size_bytes: int
    original_url: str
    processed_url: str | None
    thumbnail_url: str | None
    width: int | None
    height: int | None
    duration_seconds: float | None
    status: str
    scan_status: str
    created_at: datetime
