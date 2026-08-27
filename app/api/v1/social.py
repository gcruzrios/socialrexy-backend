import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import OrgContext, require_permission
from app.core.exceptions import NotFoundError
from app.models.social import SocialAccount
from app.schemas.social import SocialAccountOut

router = APIRouter(prefix="/social", tags=["social"])


@router.get("/accounts", response_model=list[SocialAccountOut])
async def list_social_accounts(
    ctx: OrgContext = Depends(require_permission("social_connections.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[SocialAccount]:
    result = await db.execute(select(SocialAccount).where(SocialAccount.organization_id == ctx.organization.id))
    return list(result.scalars().all())


@router.delete("/accounts/{account_id}", status_code=204)
async def delete_social_account(
    account_id: uuid.UUID,
    ctx: OrgContext = Depends(require_permission("social_connections.manage")),
    db: AsyncSession = Depends(get_db),
) -> None:
    result = await db.execute(
        select(SocialAccount).where(SocialAccount.id == account_id, SocialAccount.organization_id == ctx.organization.id)
    )
    account = result.scalar_one_or_none()
    if account is None:
        raise NotFoundError("Social account")
    await db.delete(account)
