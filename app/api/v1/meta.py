import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import OrgContext, require_permission
from app.models.enums import MetaConnectionStatus
from app.models.oauth import DataDeletionRequest, OAuthState
from app.models.social import SocialConnection
from app.schemas.social import MetaConnectStart, MetaConnectionHealthOut
from app.services.meta_service import (
    MetaAuthService,
    MetaComplianceService,
    TokenHealthWorker,
    generate_confirmation_code,
)

router = APIRouter(prefix="/meta", tags=["meta"])
settings = get_settings()
auth_service = MetaAuthService()
compliance_service = MetaComplianceService()
health_checker = TokenHealthWorker()

STATE_TTL_MINUTES = 10


@router.get("/connect", response_model=MetaConnectStart)
async def meta_connect(
    ctx: OrgContext = Depends(require_permission("social_connections.manage")),
    db: AsyncSession = Depends(get_db),
) -> MetaConnectStart:
    state = secrets.token_urlsafe(32)
    db.add(
        OAuthState(
            organization_id=ctx.organization.id,
            user_id=ctx.membership.user_id,
            provider="meta",
            state_token=state,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=STATE_TTL_MINUTES),
        )
    )
    await db.flush()

    redirect_uri = "https://app.rexy.local/integrations/meta/callback"  # TODO: source from settings per environment
    authorize_url = await auth_service.build_authorize_url(state, redirect_uri)
    return MetaConnectStart(authorize_url=authorize_url, state=state)


@router.get("/callback")
async def meta_callback(code: str, state: str, db: AsyncSession = Depends(get_db)) -> dict:
    result = await db.execute(select(OAuthState).where(OAuthState.state_token == state, OAuthState.provider == "meta"))
    oauth_state = result.scalar_one_or_none()
    if oauth_state is None or oauth_state.consumed_at is not None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or already-used state")
    if oauth_state.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "State expired, restart the connection flow")

    oauth_state.consumed_at = datetime.now(timezone.utc)
    await db.flush()

    try:
        await auth_service.exchange_code_for_token(code)
    except NotImplementedError as exc:
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, str(exc)) from exc


@router.get("/connections/health", response_model=list[MetaConnectionHealthOut])
async def meta_connections_health(
    ctx: OrgContext = Depends(require_permission("social_connections.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[MetaConnectionHealthOut]:
    """§6b: lets the frontend render a proactive "reconnect" banner."""
    result = await db.execute(
        select(SocialConnection).where(SocialConnection.organization_id == ctx.organization.id, SocialConnection.provider == "meta")
    )
    connections = result.scalars().all()

    out = []
    for conn in connections:
        status_value = conn.status
        if status_value == MetaConnectionStatus.ACTIVE and health_checker.needs_attention(conn.token_expires_at):
            status_value = MetaConnectionStatus.EXPIRING_SOON
        out.append(
            MetaConnectionHealthOut(
                id=conn.id,
                provider=conn.provider,
                status=status_value,
                token_expires_at=conn.token_expires_at,
                last_refreshed_at=conn.last_refreshed_at,
            )
        )
    return out


@router.post("/deauthorize", status_code=200)
async def meta_deauthorize(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """§6c: Meta calls this when a user removes the app from Facebook settings."""
    if not settings.meta_app_secret:
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "Meta app not configured")

    body = await request.body()
    if not compliance_service.verify_webhook_signature(body, x_hub_signature_256, settings.meta_app_secret):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid webhook signature")

    form = await request.form()
    meta_user_id = str(form.get("user_id", ""))

    result = await db.execute(select(SocialConnection).where(SocialConnection.external_user_id == meta_user_id))
    for conn in result.scalars().all():
        conn.status = MetaConnectionStatus.REVOKED
        # TODO: pause dependent PublicationJobs (set FAILED, error_code=TOKEN_EXPIRED)

    return {"confirmation_code": generate_confirmation_code()}


@router.post("/data-deletion")
async def meta_data_deletion(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """§6c / §20b: Meta's Data Deletion Request callback."""
    if not settings.meta_app_secret:
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "Meta app not configured")

    body = await request.body()
    if not compliance_service.verify_webhook_signature(body, x_hub_signature_256, settings.meta_app_secret):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid webhook signature")

    form = await request.form()
    meta_user_id = str(form.get("user_id", ""))
    confirmation_code = generate_confirmation_code()

    db.add(
        DataDeletionRequest(
            initiated_by="meta",
            meta_user_id=meta_user_id,
            confirmation_code=confirmation_code,
            status_url=f"https://api.rexy.local/api/v1/meta/data-deletion/{confirmation_code}",
            requested_at=datetime.now(timezone.utc),
        )
    )
    await db.flush()

    return {
        "url": f"https://api.rexy.local/api/v1/meta/data-deletion/{confirmation_code}",
        "confirmation_code": confirmation_code,
    }


@router.get("/data-deletion/{confirmation_code}")
async def meta_data_deletion_status(confirmation_code: str, db: AsyncSession = Depends(get_db)) -> dict:
    result = await db.execute(select(DataDeletionRequest).where(DataDeletionRequest.confirmation_code == confirmation_code))
    req = result.scalar_one_or_none()
    if req is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown confirmation code")
    return {"confirmation_code": req.confirmation_code, "status": req.status}
