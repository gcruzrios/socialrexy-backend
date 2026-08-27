from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import OrgContext, require_permission
from app.models.analytics import AnalyticsSnapshot
from app.schemas.analytics import AnalyticsOverviewOut, PublicationAnalyticsOut

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview", response_model=AnalyticsOverviewOut)
async def analytics_overview(
    ctx: OrgContext = Depends(require_permission("analytics.view")),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsOverviewOut:
    """
    §17: reads stored snapshots rather than querying providers live. Real
    numbers depend on AccountMetric/PublicationMetric ingestion (§21
    analytics synchronization worker), which is not wired yet -- this
    endpoint is fully functional over whatever snapshots exist, which today
    is none, by design rather than by omission.
    """
    result = await db.execute(
        select(
            func.count(AnalyticsSnapshot.id),
            func.min(AnalyticsSnapshot.snapshot_date),
            func.max(AnalyticsSnapshot.snapshot_date),
        ).where(AnalyticsSnapshot.organization_id == ctx.organization.id)
    )
    total, start, end = result.one()

    snapshots = (
        (await db.execute(select(AnalyticsSnapshot).where(AnalyticsSnapshot.organization_id == ctx.organization.id)))
        .scalars()
        .all()
    )
    aggregated: dict[str, float] = defaultdict(float)
    for snap in snapshots:
        for key, value in snap.metrics.items():
            if isinstance(value, (int, float)):
                aggregated[key] += value

    return AnalyticsOverviewOut(
        total_snapshots=total or 0,
        date_range_start=start,
        date_range_end=end,
        aggregated_metrics=dict(aggregated),
    )


@router.get("/publications", response_model=list[PublicationAnalyticsOut])
async def analytics_publications(
    ctx: OrgContext = Depends(require_permission("analytics.view")),
    db: AsyncSession = Depends(get_db),
) -> list[PublicationAnalyticsOut]:
    result = await db.execute(
        select(AnalyticsSnapshot)
        .where(AnalyticsSnapshot.organization_id == ctx.organization.id, AnalyticsSnapshot.content_id.isnot(None))
        .order_by(AnalyticsSnapshot.snapshot_date.desc())
    )
    return [
        PublicationAnalyticsOut(content_id=snap.content_id, snapshot_date=snap.snapshot_date, metrics=snap.metrics)
        for snap in result.scalars().all()
    ]
