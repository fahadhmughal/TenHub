from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_tenant_membership, get_current_user, get_tenant_aware_db, get_password_hash
from app.database import get_db
from app.models import Tenant, TenantMembership, User
from app.schemas import InviteMemberRequest, TenantCreate, TenantMemberRead, TenantRead


router = APIRouter(prefix="/tenants", tags=["Tenant Management"])


@router.post("", response_model=TenantRead, status_code=status.HTTP_201_CREATED)
async def create_tenant(payload: TenantCreate, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> Tenant:
    existing = await db.execute(select(Tenant).where(Tenant.slug == payload.slug))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tenant slug already exists")

    tenant = Tenant(name=payload.name, slug=payload.slug)
    db.add(tenant)
    await db.flush()
    db.add(TenantMembership(tenant_id=tenant.id, user_id=current_user.id, role="admin"))
    await db.commit()
    await db.refresh(tenant)
    return tenant


@router.get("", response_model=list[TenantRead])
async def list_tenants(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> list[Tenant]:
    result = await db.execute(
        select(Tenant)
        .join(TenantMembership, TenantMembership.tenant_id == Tenant.id)
        .where(TenantMembership.user_id == current_user.id)
        .order_by(Tenant.created_at.desc())
    )
    return list(result.scalars().all())


@router.get("/{tenant_id}/members", response_model=list[TenantMemberRead])
async def list_members(
    tenant_id: UUID,
    membership: TenantMembership = Depends(get_current_tenant_membership),
    tenant_db: AsyncSession = Depends(get_tenant_aware_db),
) -> list[TenantMemberRead]:
    if membership.tenant_id != tenant_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant mismatch")
    result = await tenant_db.execute(
        select(TenantMembership, User)
        .join(User, User.id == TenantMembership.user_id)
        .where(TenantMembership.tenant_id == tenant_id)
        .order_by(TenantMembership.created_at.asc())
    )
    rows = result.all()
    return [
        TenantMemberRead(
            membership_id=member.id,
            user_id=user.id,
            email=user.email,
            role=member.role,
            joined_at=member.created_at,
        )
        for member, user in rows
    ]


@router.post("/{tenant_id}/invite", status_code=status.HTTP_201_CREATED)
async def invite_member(
    tenant_id: UUID,
    payload: InviteMemberRequest,
    membership: TenantMembership = Depends(get_current_tenant_membership),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    if membership.tenant_id != tenant_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant mismatch")
    if membership.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")
    if payload.role not in {"admin", "member", "viewer"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role")

    result = await db.execute(select(User).where(User.email == payload.email.lower()))
    user = result.scalar_one_or_none()
    if user is None:
        user = User(email=payload.email.lower(), password_hash=get_password_hash("ChangeMe123!"))
        db.add(user)
        await db.flush()

    existing_membership = await db.execute(
        select(TenantMembership).where(TenantMembership.tenant_id == tenant_id, TenantMembership.user_id == user.id)
    )
    if existing_membership.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User already in tenant")

    db.add(TenantMembership(tenant_id=tenant_id, user_id=user.id, role=payload.role))
    await db.commit()
    return {"message": "Member invited"}
