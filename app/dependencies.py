from fastapi import Depends, HTTPException, status

from app.core.security import get_current_tenant_membership
from app.models import TenantMembership


async def require_admin(
    membership: TenantMembership = Depends(get_current_tenant_membership),
) -> TenantMembership:
    if membership.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")
    return membership
