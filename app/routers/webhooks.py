import json
from datetime import UTC, datetime
from uuid import UUID

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db, set_tenant_context
from app.models import AuditLog, Subscription, Tenant


stripe.api_key = settings.STRIPE_SECRET_KEY
router = APIRouter(prefix="/webhooks", tags=["Webhooks"])


@router.post("/stripe")
async def stripe_webhook(request: Request, db: AsyncSession = Depends(get_db)) -> dict[str, bool]:
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")
    if not sig_header:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing signature")
    try:
        event = stripe.Webhook.construct_event(payload, sig_header, settings.STRIPE_WEBHOOK_SECRET)
    except stripe.error.SignatureVerificationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid signature") from exc

    event_type = event["type"]
    data = event["data"]["object"]

    if event_type == "checkout.session.completed":
        tenant_id = data.get("metadata", {}).get("tenant_id")
        if tenant_id:
            await _mark_subscription(db, UUID(tenant_id), "active", data.get("customer"), data.get("subscription"))
    elif event_type == "invoice.payment_failed":
        subscription_id = data.get("subscription")
        await _update_by_subscription_id(db, subscription_id, "past_due")
    elif event_type == "customer.subscription.deleted":
        subscription_id = data.get("id")
        await _update_by_subscription_id(db, subscription_id, "canceled")

    await db.commit()
    return {"received": True}


async def _mark_subscription(
    db: AsyncSession,
    tenant_id: UUID,
    status_value: str,
    customer_id: str | None,
    stripe_subscription_id: str | None,
) -> None:
    subscription = (await db.execute(select(Subscription).where(Subscription.tenant_id == tenant_id))).scalar_one_or_none()
    tenant = await db.get(Tenant, tenant_id)
    if tenant is None:
        return
    if subscription is None:
        subscription = Subscription(tenant_id=tenant_id)
        db.add(subscription)

    subscription.status = status_value
    subscription.stripe_customer_id = customer_id
    subscription.stripe_subscription_id = stripe_subscription_id
    tenant.plan = "pro" if status_value == "active" else "free"

    await set_tenant_context(db, tenant_id)
    db.add(
        AuditLog(
            tenant_id=tenant_id,
            action=f"billing.subscription.{status_value}",
            metadata_json=json.dumps({"status": status_value, "at": datetime.now(UTC).isoformat()}),
        )
    )


async def _update_by_subscription_id(db: AsyncSession, stripe_subscription_id: str | None, status_value: str) -> None:
    if not stripe_subscription_id:
        return
    subscription = (
        await db.execute(select(Subscription).where(Subscription.stripe_subscription_id == stripe_subscription_id))
    ).scalar_one_or_none()
    if subscription is None:
        return
    await _mark_subscription(
        db=db,
        tenant_id=subscription.tenant_id,
        status_value=status_value,
        customer_id=subscription.stripe_customer_id,
        stripe_subscription_id=subscription.stripe_subscription_id,
    )
