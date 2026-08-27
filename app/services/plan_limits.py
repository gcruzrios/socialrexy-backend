import calendar
import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import PlanLimitReachedError
from app.models.billing import UsageCounter

settings = get_settings()

SOFT_WARN_RATIO = 0.8


def _current_period() -> tuple[date, date]:
    today = date.today()
    period_start = today.replace(day=1)
    last_day = calendar.monthrange(today.year, today.month)[1]
    period_end = today.replace(day=last_day)
    return period_start, period_end


async def _get_or_create_counter(db: AsyncSession, organization_id: uuid.UUID) -> UsageCounter:
    period_start, period_end = _current_period()

    result = await db.execute(
        select(UsageCounter).where(
            UsageCounter.organization_id == organization_id,
            UsageCounter.period_start == period_start,
        )
    )
    counter = result.scalar_one_or_none()
    if counter is not None:
        return counter

    # Idempotent under concurrent first-use of the month: ON CONFLICT DO
    # NOTHING then re-select, rather than racing two INSERTs.
    stmt = (
        pg_insert(UsageCounter)
        .values(
            organization_id=organization_id,
            period_start=period_start,
            period_end=period_end,
            ai_tokens_used=0,
            ai_tokens_budget=settings.default_monthly_ai_token_budget,
            publications_used=0,
            video_processing_minutes_used=0,
        )
        .on_conflict_do_nothing(index_elements=["organization_id", "period_start"])
    )
    await db.execute(stmt)

    result = await db.execute(
        select(UsageCounter).where(
            UsageCounter.organization_id == organization_id,
            UsageCounter.period_start == period_start,
        )
    )
    return result.scalar_one()


@dataclass
class UsageReservation:
    counter: UsageCounter
    warn_soft_limit: bool


async def reserve_ai_tokens(db: AsyncSession, organization_id: uuid.UUID, estimated_tokens: int) -> UsageReservation:
    """
    Reserve-then-commit (§19b): increments usage BEFORE the AI call executes.
    Callers must call `release_ai_tokens` with the same amount if the
    downstream generation call fails, to avoid stranding quota.
    """
    counter = await _get_or_create_counter(db, organization_id)

    projected = counter.ai_tokens_used + estimated_tokens
    if projected > counter.ai_tokens_budget:
        raise PlanLimitReachedError(
            f"Monthly AI token budget exceeded ({counter.ai_tokens_used}/{counter.ai_tokens_budget})"
        )

    counter.ai_tokens_used = projected
    await db.flush()

    warn = counter.ai_tokens_budget > 0 and projected >= counter.ai_tokens_budget * SOFT_WARN_RATIO
    return UsageReservation(counter=counter, warn_soft_limit=warn)


async def release_ai_tokens(db: AsyncSession, organization_id: uuid.UUID, amount: int) -> None:
    counter = await _get_or_create_counter(db, organization_id)
    counter.ai_tokens_used = max(0, counter.ai_tokens_used - amount)
    await db.flush()


async def get_usage(db: AsyncSession, organization_id: uuid.UUID) -> UsageCounter:
    return await _get_or_create_counter(db, organization_id)
