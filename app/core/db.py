from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import text

from app.core.config import get_settings

settings = get_settings()

engine = create_async_engine(settings.database_url, pool_pre_ping=True, echo=False)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """
    `eager_defaults=True` makes SQLAlchemy fetch server-generated columns
    (server_default/onupdate timestamps, etc.) via RETURNING immediately on
    flush, instead of marking them "expired" for lazy-load on next access.
    Async ORM attribute access outside an explicit `await` (e.g. during
    FastAPI's response serialization) cannot satisfy a lazy-load and raises
    MissingGreenlet, so this is required, not just an optimization.
    """

    __mapper_args__ = {"eager_defaults": True}


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    One session == one transaction == one request. `SET LOCAL`-backed tenant
    context (set_tenant_context/set_user_context) only lives for the current
    transaction, so it must be re-applied every request rather than cached
    on a pooled connection.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def set_tenant_context(session: AsyncSession, organization_id: str) -> None:
    """
    Sets the `app.current_org_id` session variable for the current transaction,
    which every Row-Level Security policy (see §4 of the spec / Alembic migration
    0002) filters on. This is defense in depth: even if a service/repository
    method forgets an `organization_id` filter, Postgres itself will not return
    rows belonging to another tenant.

    Must be called after a transaction has started (i.e. after the first
    statement or an explicit `session.begin()`), because SET LOCAL is scoped to
    the current transaction only and is reset on commit/rollback.
    """
    await session.execute(
        text("SELECT set_config('app.current_org_id', :org_id, true)"),
        {"org_id": str(organization_id)},
    )


async def set_user_context(session: AsyncSession, user_id: str) -> None:
    """
    Sets `app.current_user_id`, which the `organization_members` RLS policy
    (alembic 0002) uses to let an authenticated user see their own
    membership rows across all organizations before a specific tenant
    context has been selected (e.g. the "list my organizations" endpoint).
    """
    await session.execute(
        text("SELECT set_config('app.current_user_id', :user_id, true)"),
        {"user_id": str(user_id)},
    )
