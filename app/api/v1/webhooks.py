from fastapi import APIRouter, HTTPException, Request, status

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/stripe")
async def stripe_webhook(request: Request) -> dict:
    """
    §19b: `invoice.paid`, `invoice.payment_failed`, `customer.subscription.updated`
    should drive `subscriptions.status`. Stripe is not configured yet
    (no STRIPE_* settings exist), so this intentionally 501s rather than
    accepting unverified webhook payloads.
    """
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "Stripe is not configured yet")
