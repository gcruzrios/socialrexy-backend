import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import OrgContext, require_permission
from app.core.exceptions import NotFoundError, ValidationAppError
from app.models.social import WordPressSite
from app.schemas.social import WordPressConnectRequest, WordPressSiteOut, WordPressTestResult
from app.services.encryption import encrypt_token
from app.services.wordpress_service import WordPressService

router = APIRouter(prefix="/wordpress", tags=["wordpress"])
wp_service = WordPressService()


@router.get("", response_model=list[WordPressSiteOut])
async def list_wordpress_sites(
    ctx: OrgContext = Depends(require_permission("wordpress_sites.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[WordPressSite]:
    result = await db.execute(select(WordPressSite).where(WordPressSite.organization_id == ctx.organization.id))
    return list(result.scalars().all())


@router.post("/connect", response_model=WordPressSiteOut, status_code=201)
async def connect_wordpress(
    payload: WordPressConnectRequest,
    ctx: OrgContext = Depends(require_permission("wordpress_sites.manage")),
    db: AsyncSession = Depends(get_db),
) -> WordPressSite:
    """§9 security note: validated with a live test call before being stored."""
    test_result = await wp_service.test_connection(payload.site_url, payload.username, payload.application_password)
    if not test_result.ok:
        raise ValidationAppError(f"Could not connect to WordPress site: {test_result.detail}")

    encrypted = encrypt_token(json.dumps({"username": payload.username, "application_password": payload.application_password}))

    site = WordPressSite(
        organization_id=ctx.organization.id,
        client_id=payload.client_id,
        site_url=payload.site_url,
        auth_type=payload.auth_type,
        encrypted_credentials=encrypted,
        status="active",
    )
    db.add(site)
    await db.flush()
    return site


@router.post("/{site_id}/test", response_model=WordPressTestResult)
async def test_wordpress_site(
    site_id: uuid.UUID,
    ctx: OrgContext = Depends(require_permission("wordpress_sites.manage")),
    db: AsyncSession = Depends(get_db),
) -> WordPressTestResult:
    from app.services.encryption import decrypt_token

    result = await db.execute(
        select(WordPressSite).where(WordPressSite.id == site_id, WordPressSite.organization_id == ctx.organization.id)
    )
    site = result.scalar_one_or_none()
    if site is None:
        raise NotFoundError("WordPress site")

    creds = json.loads(decrypt_token(site.encrypted_credentials))
    test_result = await wp_service.test_connection(site.site_url, creds["username"], creds["application_password"])
    site.status = "active" if test_result.ok else "error"
    site.last_checked_at = datetime.now(timezone.utc)
    await db.flush()
    return WordPressTestResult(ok=test_result.ok, detail=test_result.detail)
