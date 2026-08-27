import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import OrgContext, require_permission
from app.core.exceptions import NotFoundError
from app.models.campaign import Campaign
from app.schemas.campaign import CampaignCreate, CampaignOut, CampaignUpdate

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


async def _get_campaign_or_404(db: AsyncSession, ctx: OrgContext, campaign_id: uuid.UUID) -> Campaign:
    result = await db.execute(
        select(Campaign).where(Campaign.id == campaign_id, Campaign.organization_id == ctx.organization.id)
    )
    campaign = result.scalar_one_or_none()
    if campaign is None:
        raise NotFoundError("Campaign")
    return campaign


@router.get("", response_model=list[CampaignOut])
async def list_campaigns(
    client_id: uuid.UUID | None = None,
    ctx: OrgContext = Depends(require_permission("clients.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[Campaign]:
    stmt = select(Campaign).where(Campaign.organization_id == ctx.organization.id)
    if client_id is not None:
        stmt = stmt.where(Campaign.client_id == client_id)
    result = await db.execute(stmt.order_by(Campaign.created_at.desc()))
    return list(result.scalars().all())


@router.post("", response_model=CampaignOut, status_code=201)
async def create_campaign(
    payload: CampaignCreate,
    ctx: OrgContext = Depends(require_permission("clients.manage")),
    db: AsyncSession = Depends(get_db),
) -> Campaign:
    campaign = Campaign(organization_id=ctx.organization.id, **payload.model_dump())
    db.add(campaign)
    await db.flush()
    return campaign


@router.get("/{campaign_id}", response_model=CampaignOut)
async def get_campaign(
    campaign_id: uuid.UUID,
    ctx: OrgContext = Depends(require_permission("clients.manage")),
    db: AsyncSession = Depends(get_db),
) -> Campaign:
    return await _get_campaign_or_404(db, ctx, campaign_id)


@router.patch("/{campaign_id}", response_model=CampaignOut)
async def update_campaign(
    campaign_id: uuid.UUID,
    payload: CampaignUpdate,
    ctx: OrgContext = Depends(require_permission("clients.manage")),
    db: AsyncSession = Depends(get_db),
) -> Campaign:
    campaign = await _get_campaign_or_404(db, ctx, campaign_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(campaign, field, value)
    await db.flush()
    return campaign


@router.delete("/{campaign_id}", status_code=204)
async def delete_campaign(
    campaign_id: uuid.UUID,
    ctx: OrgContext = Depends(require_permission("clients.manage")),
    db: AsyncSession = Depends(get_db),
) -> None:
    campaign = await _get_campaign_or_404(db, ctx, campaign_id)
    await db.delete(campaign)
