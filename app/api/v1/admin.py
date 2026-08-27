import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import get_current_superuser
from app.core.exceptions import NotFoundError
from app.models.organization import Organization
from app.models.user import User
from app.schemas.admin import AdminOrganizationOut, AdminUserOut

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/organizations", response_model=list[AdminOrganizationOut])
async def admin_list_organizations(
    _: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> list[Organization]:
    result = await db.execute(select(Organization).order_by(Organization.created_at.desc()))
    return list(result.scalars().all())


@router.post("/organizations/{organization_id}/deactivate", response_model=AdminOrganizationOut)
async def admin_deactivate_organization(
    organization_id: uuid.UUID,
    _: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> Organization:
    result = await db.execute(select(Organization).where(Organization.id == organization_id))
    org = result.scalar_one_or_none()
    if org is None:
        raise NotFoundError("Organization")
    org.is_active = False
    await db.flush()
    return org


@router.post("/organizations/{organization_id}/reactivate", response_model=AdminOrganizationOut)
async def admin_reactivate_organization(
    organization_id: uuid.UUID,
    _: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> Organization:
    result = await db.execute(select(Organization).where(Organization.id == organization_id))
    org = result.scalar_one_or_none()
    if org is None:
        raise NotFoundError("Organization")
    org.is_active = True
    await db.flush()
    return org


@router.get("/users", response_model=list[AdminUserOut])
async def admin_list_users(
    _: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> list[User]:
    result = await db.execute(select(User).order_by(User.created_at.desc()))
    return list(result.scalars().all())
