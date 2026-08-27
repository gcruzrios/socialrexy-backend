import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import OrgContext, require_permission
from app.core.exceptions import NotFoundError
from app.models.media import MediaAsset
from app.schemas.media import MediaAssetCreate, MediaAssetOut

router = APIRouter(prefix="/media", tags=["media"])


@router.get("", response_model=list[MediaAssetOut])
async def list_media(
    client_id: uuid.UUID | None = None,
    ctx: OrgContext = Depends(require_permission("media.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[MediaAsset]:
    stmt = select(MediaAsset).where(MediaAsset.organization_id == ctx.organization.id)
    if client_id is not None:
        stmt = stmt.where(MediaAsset.client_id == client_id)
    result = await db.execute(stmt.order_by(MediaAsset.created_at.desc()))
    return list(result.scalars().all())


@router.post("", response_model=MediaAssetOut, status_code=201)
async def register_media(
    payload: MediaAssetCreate,
    ctx: OrgContext = Depends(require_permission("media.manage")),
    db: AsyncSession = Depends(get_db),
) -> MediaAsset:
    asset = MediaAsset(
        organization_id=ctx.organization.id,
        created_by=ctx.membership.user_id,
        status="uploaded",
        scan_status="pending",
        **payload.model_dump(),
    )
    db.add(asset)
    await db.flush()
    return asset


@router.get("/{media_id}", response_model=MediaAssetOut)
async def get_media(
    media_id: uuid.UUID,
    ctx: OrgContext = Depends(require_permission("media.manage")),
    db: AsyncSession = Depends(get_db),
) -> MediaAsset:
    result = await db.execute(
        select(MediaAsset).where(MediaAsset.id == media_id, MediaAsset.organization_id == ctx.organization.id)
    )
    asset = result.scalar_one_or_none()
    if asset is None:
        raise NotFoundError("Media asset")
    return asset


@router.delete("/{media_id}", status_code=204)
async def delete_media(
    media_id: uuid.UUID,
    ctx: OrgContext = Depends(require_permission("media.manage")),
    db: AsyncSession = Depends(get_db),
) -> None:
    asset = await get_media(media_id, ctx, db)
    await db.delete(asset)
