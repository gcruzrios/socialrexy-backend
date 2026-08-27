import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import OrgContext, require_permission
from app.core.exceptions import NotFoundError
from app.models.publication import PublicationJob
from app.schemas.publication import PublicationJobOut

router = APIRouter(prefix="/publications", tags=["publications"])


@router.get("", response_model=list[PublicationJobOut])
async def list_publications(
    status_filter: str | None = None,
    ctx: OrgContext = Depends(require_permission("content.schedule")),
    db: AsyncSession = Depends(get_db),
) -> list[PublicationJob]:
    """§14b dead-letter inspection surface: `?status=failed` for support/UI."""
    stmt = select(PublicationJob).where(PublicationJob.organization_id == ctx.organization.id)
    if status_filter is not None:
        stmt = stmt.where(PublicationJob.status == status_filter.upper())
    result = await db.execute(stmt.order_by(PublicationJob.scheduled_at.desc()))
    return list(result.scalars().all())


@router.get("/{job_id}", response_model=PublicationJobOut)
async def get_publication(
    job_id: uuid.UUID,
    ctx: OrgContext = Depends(require_permission("content.schedule")),
    db: AsyncSession = Depends(get_db),
) -> PublicationJob:
    result = await db.execute(
        select(PublicationJob).where(PublicationJob.id == job_id, PublicationJob.organization_id == ctx.organization.id)
    )
    job = result.scalar_one_or_none()
    if job is None:
        raise NotFoundError("Publication job")
    return job


@router.post("/{job_id}/publish", response_model=PublicationJobOut)
async def publish_now(
    job_id: uuid.UUID,
    ctx: OrgContext = Depends(require_permission("content.schedule")),
    db: AsyncSession = Depends(get_db),
) -> PublicationJob:
    """
    Forces immediate publish of a job instead of waiting for its
    `scheduled_at`. Actual delivery to Meta/WordPress is background-worker
    territory (§21) and depends on the Meta connector (§6) being wired to
    real credentials -- not yet true for this build, so this intentionally
    returns 501 rather than silently leaving the job stuck.
    """
    job = await get_publication(job_id, ctx, db)
    raise HTTPException(
        status.HTTP_501_NOT_IMPLEMENTED,
        f"Publishing worker not wired yet (job {job.id} left in status '{job.status}')",
    )
