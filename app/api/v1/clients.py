import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import OrgContext, require_permission
from app.core.exceptions import NotFoundError
from app.models.client import BrandProfile, Client, ClientContentPillar
from app.schemas.client import (
    BrandProfileOut,
    BrandProfileUpsert,
    ClientCreate,
    ClientOut,
    ClientUpdate,
    ContentPillarOut,
    ContentPillarTarget,
)
from app.services.audit import record_audit_log

router = APIRouter(prefix="/clients", tags=["clients"])


async def _get_client_or_404(db: AsyncSession, ctx: OrgContext, client_id: uuid.UUID) -> Client:
    result = await db.execute(
        select(Client).where(Client.id == client_id, Client.organization_id == ctx.organization.id)
    )
    client = result.scalar_one_or_none()
    if client is None:
        raise NotFoundError("Client")
    return client


@router.get("", response_model=list[ClientOut])
async def list_clients(
    ctx: OrgContext = Depends(require_permission("clients.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[Client]:
    result = await db.execute(select(Client).where(Client.organization_id == ctx.organization.id).order_by(Client.created_at.desc()))
    return list(result.scalars().all())


@router.post("", response_model=ClientOut, status_code=201)
async def create_client(
    payload: ClientCreate,
    ctx: OrgContext = Depends(require_permission("clients.manage")),
    db: AsyncSession = Depends(get_db),
) -> Client:
    client = Client(organization_id=ctx.organization.id, **payload.model_dump())
    db.add(client)
    await db.flush()
    await record_audit_log(
        db,
        organization_id=ctx.organization.id,
        actor_user_id=ctx.membership.user_id,
        action="client.created",
        entity_type="client",
        entity_id=client.id,
        after_state=payload.model_dump(mode="json"),
    )
    return client


@router.get("/{client_id}", response_model=ClientOut)
async def get_client(
    client_id: uuid.UUID,
    ctx: OrgContext = Depends(require_permission("clients.manage")),
    db: AsyncSession = Depends(get_db),
) -> Client:
    return await _get_client_or_404(db, ctx, client_id)


@router.patch("/{client_id}", response_model=ClientOut)
async def update_client(
    client_id: uuid.UUID,
    payload: ClientUpdate,
    ctx: OrgContext = Depends(require_permission("clients.manage")),
    db: AsyncSession = Depends(get_db),
) -> Client:
    client = await _get_client_or_404(db, ctx, client_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(client, field, value)
    await db.flush()
    return client


@router.delete("/{client_id}", status_code=204)
async def delete_client(
    client_id: uuid.UUID,
    ctx: OrgContext = Depends(require_permission("clients.manage")),
    db: AsyncSession = Depends(get_db),
) -> None:
    client = await _get_client_or_404(db, ctx, client_id)
    await db.delete(client)


@router.get("/{client_id}/brand-profile", response_model=BrandProfileOut)
async def get_brand_profile(
    client_id: uuid.UUID,
    ctx: OrgContext = Depends(require_permission("brand_profiles.manage")),
    db: AsyncSession = Depends(get_db),
) -> BrandProfile:
    await _get_client_or_404(db, ctx, client_id)
    result = await db.execute(
        select(BrandProfile).where(BrandProfile.client_id == client_id, BrandProfile.organization_id == ctx.organization.id)
    )
    profile = result.scalar_one_or_none()
    if profile is None:
        raise NotFoundError("Brand profile")
    return profile


@router.put("/{client_id}/brand-profile", response_model=BrandProfileOut)
async def upsert_brand_profile(
    client_id: uuid.UUID,
    payload: BrandProfileUpsert,
    ctx: OrgContext = Depends(require_permission("brand_profiles.manage")),
    db: AsyncSession = Depends(get_db),
) -> BrandProfile:
    await _get_client_or_404(db, ctx, client_id)
    result = await db.execute(
        select(BrandProfile).where(BrandProfile.client_id == client_id, BrandProfile.organization_id == ctx.organization.id)
    )
    profile = result.scalar_one_or_none()
    data = payload.model_dump()
    if profile is None:
        profile = BrandProfile(organization_id=ctx.organization.id, client_id=client_id, **data)
        db.add(profile)
    else:
        for field, value in data.items():
            setattr(profile, field, value)
    await db.flush()
    return profile


@router.get("/{client_id}/content-pillars", response_model=list[ContentPillarOut])
async def list_content_pillars(
    client_id: uuid.UUID,
    ctx: OrgContext = Depends(require_permission("brand_profiles.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[ClientContentPillar]:
    await _get_client_or_404(db, ctx, client_id)
    result = await db.execute(
        select(ClientContentPillar).where(
            ClientContentPillar.client_id == client_id, ClientContentPillar.organization_id == ctx.organization.id
        )
    )
    return list(result.scalars().all())


@router.put("/{client_id}/content-pillars", response_model=list[ContentPillarOut])
async def set_content_pillars(
    client_id: uuid.UUID,
    targets: list[ContentPillarTarget],
    ctx: OrgContext = Depends(require_permission("brand_profiles.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[ClientContentPillar]:
    await _get_client_or_404(db, ctx, client_id)

    for target in targets:
        stmt = (
            pg_insert(ClientContentPillar)
            .values(
                organization_id=ctx.organization.id,
                client_id=client_id,
                pillar=target.pillar,
                target_percentage=target.target_percentage,
            )
            .on_conflict_do_update(
                index_elements=["client_id", "pillar"],
                set_={"target_percentage": target.target_percentage},
            )
        )
        await db.execute(stmt)
    await db.flush()

    result = await db.execute(
        select(ClientContentPillar).where(
            ClientContentPillar.client_id == client_id, ClientContentPillar.organization_id == ctx.organization.id
        )
    )
    return list(result.scalars().all())
