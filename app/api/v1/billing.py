from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import OrgContext, require_permission
from app.core.exceptions import NotFoundError
from app.models.billing import Subscription
from app.schemas.billing import CheckoutSessionOut, CheckoutSessionRequest, SubscriptionOut

router = APIRouter(prefix="/billing", tags=["billing"])


@router.get("/subscription", response_model=SubscriptionOut)
async def get_subscription(
    ctx: OrgContext = Depends(require_permission("billing.manage")),
    db: AsyncSession = Depends(get_db),
) -> Subscription:
    result = await db.execute(select(Subscription).where(Subscription.organization_id == ctx.organization.id))
    sub = result.scalar_one_or_none()
    if sub is None:
        raise NotFoundError("Subscription")
    return sub


@router.get("/invoices")
async def list_invoices(
    ctx: OrgContext = Depends(require_permission("billing.manage")),
) -> list:
    """Stripe is not wired yet (§2/§19b) -- returns an empty list rather than fabricating invoices."""
    return []


@router.post("/checkout-session", response_model=CheckoutSessionOut)
async def create_checkout_session(
    payload: CheckoutSessionRequest,
    ctx: OrgContext = Depends(require_permission("billing.manage")),
) -> CheckoutSessionOut:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "Stripe is not configured yet")
