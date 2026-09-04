import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db, set_tenant_context
from app.core.deps import OrgContext, require_permission
from app.models.enums import MetaConnectionStatus
from app.models.oauth import DataDeletionRequest, OAuthState
from app.models.social import SocialAccount, SocialConnection
from app.schemas.social import (
    MetaCallbackResult,
    MetaConnectStart,
    MetaConnectionHealthOut,
    MetaPageOut,
)
from app.services.encryption import encrypt_token
from app.services.meta_service import (
    MetaAPIError,
    MetaAuthService,
    MetaComplianceService,
    MetaNotConfiguredError,
    MetaPageService,
    TokenHealthWorker,
    generate_confirmation_code,
)

router = APIRouter(prefix="/meta", tags=["meta"])
settings = get_settings()
auth_service = MetaAuthService()
page_service = MetaPageService()
compliance_service = MetaComplianceService()
health_checker = TokenHealthWorker()

STATE_TTL_MINUTES = 10


def _callback_redirect_uri() -> str:
    return f"{settings.public_api_base_url.rstrip('/')}/api/v1/meta/callback"


@router.get("/connect", response_model=MetaConnectStart)
async def meta_connect(
    ctx: OrgContext = Depends(require_permission("social_connections.manage")),
    db: AsyncSession = Depends(get_db),
) -> MetaConnectStart:
    state = secrets.token_urlsafe(32)
    redirect_uri = _callback_redirect_uri()
    db.add(
        OAuthState(
            organization_id=ctx.organization.id,
            user_id=ctx.membership.user_id,
            provider="meta",
            state_token=state,
            redirect_uri=redirect_uri,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=STATE_TTL_MINUTES),
        )
    )
    await db.flush()

    try:
        authorize_url = await auth_service.build_authorize_url(state, redirect_uri)
    except MetaNotConfiguredError as exc:
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, str(exc)) from exc
    return MetaConnectStart(authorize_url=authorize_url, state=state)


@router.get("/callback", response_model=MetaCallbackResult)
async def meta_callback(
    state: str,
    code: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """
    Browser redirect target for Facebook Login. Auth comes from the opaque
    `state` token (bound to an org + user in /connect), not a JWT -- the
    browser arrives here without our Authorization header.
    """
    result = await db.execute(
        select(OAuthState).where(OAuthState.state_token == state, OAuthState.provider == "meta")
    )
    oauth_state = result.scalar_one_or_none()
    if oauth_state is None or oauth_state.consumed_at is not None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or already-used state")
    if oauth_state.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "State expired, restart the connection flow")

    oauth_state.consumed_at = datetime.now(timezone.utc)
    await db.flush()

    if error or not code:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Meta authorization failed: {error_description or error or 'no code returned'}",
        )
    if oauth_state.organization_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "OAuth state has no organization context")

    org_id = oauth_state.organization_id
    # No X-Organization-Id header on a browser redirect, so set the RLS
    # tenant session variable explicitly before touching tenant tables.
    await set_tenant_context(db, str(org_id))

    redirect_uri = oauth_state.redirect_uri or _callback_redirect_uri()
    try:
        bundle = await auth_service.exchange_code_for_token(code, redirect_uri)
        pages = await page_service.list_pages(bundle.access_token)
    except MetaNotConfiguredError as exc:
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, str(exc)) from exc
    except MetaAPIError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Meta API error: {exc.detail}") from exc

    now = datetime.now(timezone.utc)

    conn_result = await db.execute(
        select(SocialConnection).where(
            SocialConnection.organization_id == org_id,
            SocialConnection.provider == "meta",
            SocialConnection.external_user_id == bundle.external_user_id,
        )
    )
    connection = conn_result.scalar_one_or_none()
    if connection is None:
        connection = SocialConnection(
            organization_id=org_id,
            provider="meta",
            external_user_id=bundle.external_user_id,
        )
        db.add(connection)
    connection.encrypted_access_token = encrypt_token(bundle.access_token)
    connection.token_expires_at = bundle.expires_at
    connection.last_refreshed_at = now
    connection.scopes = bundle.scopes
    connection.status = MetaConnectionStatus.ACTIVE
    await db.flush()

    existing_result = await db.execute(
        select(SocialAccount).where(
            SocialAccount.organization_id == org_id,
            SocialAccount.connection_id == connection.id,
        )
    )
    existing_by_ext = {a.external_account_id: a for a in existing_result.scalars().all()}

    seen_ext_ids: set[str] = set()
    for page in pages:
        seen_ext_ids.add(page.external_page_id)
        account = existing_by_ext.get(page.external_page_id)
        if account is None:
            account = SocialAccount(
                organization_id=org_id,
                connection_id=connection.id,
                platform="facebook",
                external_account_id=page.external_page_id,
            )
            db.add(account)
        account.name = page.name
        account.username = page.instagram_username
        account.account_type = page.category
        account.profile_image_url = page.picture_url
        account.status = "active"
        account.encrypted_access_token = (
            encrypt_token(page.access_token) if page.access_token else None
        )
        account.metadata_json = {
            "tasks": page.tasks,
            "has_linked_instagram": page.has_linked_instagram,
            "instagram_account_id": page.instagram_account_id,
            "instagram_username": page.instagram_username,
        }

    # A Page the user no longer administers: keep the row (publication jobs
    # may reference it) but mark it revoked so it drops out of pickers.
    for ext_id, account in existing_by_ext.items():
        if ext_id not in seen_ext_ids:
            account.status = "revoked"

    await db.flush()

    if settings.frontend_post_oauth_url:
        query = urlencode(
            {
                "status": "connected",
                "connection_id": str(connection.id),
                "pages": len(seen_ext_ids),
            }
        )
        return RedirectResponse(f"{settings.frontend_post_oauth_url}?{query}")

    return MetaCallbackResult(
        connection_id=connection.id,
        external_user_id=bundle.external_user_id,
        external_user_name=bundle.external_user_name,
        scopes=bundle.scopes,
        token_expires_at=bundle.expires_at,
        pages=[
            MetaPageOut(
                external_page_id=p.external_page_id,
                name=p.name,
                category=p.category,
                picture_url=p.picture_url,
                has_linked_instagram=p.has_linked_instagram,
                instagram_account_id=p.instagram_account_id,
                instagram_username=p.instagram_username,
            )
            for p in pages
        ],
    )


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
