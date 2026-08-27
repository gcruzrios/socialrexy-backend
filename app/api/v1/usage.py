from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import OrgContext, require_permission
from app.schemas.billing import UsageOut
from app.services.plan_limits import get_usage

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("/current", response_model=UsageOut)
async def current_usage(
    ctx: OrgContext = Depends(require_permission("analytics.view")),
    db: AsyncSession = Depends(get_db),
) -> UsageOut:
    counter = await get_usage(db, ctx.organization.id)
    percent = (counter.ai_tokens_used / counter.ai_tokens_budget * 100) if counter.ai_tokens_budget else 0.0
    return UsageOut(
        period_start=counter.period_start,
        period_end=counter.period_end,
        ai_tokens_used=counter.ai_tokens_used,
        ai_tokens_budget=counter.ai_tokens_budget,
        ai_tokens_percent_used=round(percent, 2),
        publications_used=counter.publications_used,
        video_processing_minutes_used=counter.video_processing_minutes_used,
    )
