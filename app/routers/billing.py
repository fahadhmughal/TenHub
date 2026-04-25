from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import stripe

from app.config import settings
from app.core.security import get_current_tenant_membership
from app.database import get_db
from app.models import Subscription, Tenant, TenantMembership
from app.schemas import CheckoutSessionRequest, PortalSessionRequest


stripe.api_key = settings.STRIPE_SECRET_KEY
router = APIRouter(prefix="/billing", tags=["Billing"])


async def get_or_create_stripe_customer(db: AsyncSession, tenant: Tenant) -> str:
    result = await db.execute(select(Subscription).where(Subscription.tenant_id == tenant.id))
    subscription = result.scalar_one_or_none()
    if subscription and subscription.stripe_customer_id:
        return subscription.stripe_customer_id

    customer = stripe.Customer.create(name=tenant.name, metadata={"tenant_id": str(tenant.id)})
    if subscription is None:
        subscription = Subscription(tenant_id=tenant.id, stripe_customer_id=customer["id"], status="active")
        db.add(subscription)
    else:
        subscription.stripe_customer_id = customer["id"]
    await db.commit()
    return customer["id"]


@router.post("/checkout-session")
async def create_checkout_session(
    payload: CheckoutSessionRequest,
    membership: TenantMembership = Depends(get_current_tenant_membership),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    if membership.tenant_id != payload.tenant_id or membership.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    tenant = await db.get(Tenant, payload.tenant_id)
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")

    customer_id = await get_or_create_stripe_customer(db, tenant)
    session = stripe.checkout.Session.create(
        customer=customer_id,
        mode="subscription",
        success_url=payload.success_url,
        cancel_url=payload.cancel_url,
        line_items=[{"price_data": {"currency": "usd", "product_data": {"name": "TenHub Pro"}, "unit_amount": 2900, "recurring": {"interval": "month"}}, "quantity": 1}],
    )
    return {"checkout_url": session["url"]}


@router.post("/portal-session")
async def create_portal_session(
    payload: PortalSessionRequest,
    membership: TenantMembership = Depends(get_current_tenant_membership),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    if membership.tenant_id != payload.tenant_id or membership.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")

    tenant = await db.get(Tenant, payload.tenant_id)
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")

    customer_id = await get_or_create_stripe_customer(db, tenant)
    portal = stripe.billing_portal.Session.create(customer=customer_id, return_url=payload.return_url)
    return {"portal_url": portal["url"]}
