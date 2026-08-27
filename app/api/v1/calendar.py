import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import OrgContext, require_permission
from app.models.content import ContentItem
from app.models.publication import PublicationJob
from app.schemas.calendar import CalendarEntryOut

router = APIRouter(prefix="/calendar", tags=["calendar"])


@router.get("", response_model=list[CalendarEntryOut])
async def get_calendar(
    start: datetime = Query(...),
    end: datetime = Query(...),
    client_id: uuid.UUID | None = None,
    ctx: OrgContext = Depends(require_permission("analytics.view")),
    db: AsyncSession = Depends(get_db),
) -> list[CalendarEntryOut]:
    stmt = (
        select(ContentItem, PublicationJob)
        .outerjoin(PublicationJob, PublicationJob.content_id == ContentItem.id)
        .where(
            ContentItem.organization_id == ctx.organization.id,
            ContentItem.scheduled_at.isnot(None),
            ContentItem.scheduled_at >= start,
            ContentItem.scheduled_at <= end,
        )
    )
    if client_id is not None:
        stmt = stmt.where(ContentItem.client_id == client_id)

    result = await db.execute(stmt.order_by(ContentItem.scheduled_at.asc()))

    return [
        CalendarEntryOut(
            content_id=item.id,
            client_id=item.client_id,
            channel=item.channel,
            format=item.format,
            status=item.status,
            scheduled_at=item.scheduled_at,
            timezone=item.timezone,
            caption=item.caption,
            publication_job_id=job.id if job else None,
            publication_status=job.status if job else None,
        )
        for item, job in result.all()
    ]
