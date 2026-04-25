import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.api_key_auth import hash_api_key
from app.core.security import get_current_tenant_membership, get_tenant_aware_db
from app.models import ApiKey, TenantMembership
from app.schemas import ApiKeyCreate, ApiKeyCreateResponse, ApiKeyRead


router = APIRouter(prefix="/api-keys", tags=["API Keys"])


@router.post("", response_model=ApiKeyCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    payload: ApiKeyCreate,
    membership: TenantMembership = Depends(get_current_tenant_membership),
    tenant_db: AsyncSession = Depends(get_tenant_aware_db),
) -> ApiKeyCreateResponse:
    if membership.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")

    secret = f"th_live_{secrets.token_urlsafe(32)}"
    key_hash = hash_api_key(secret)
    key_prefix = secret[:12]
    expires_at = datetime.now(UTC) + timedelta(days=payload.expiry_days or 30)

    api_key = ApiKey(
        tenant_id=membership.tenant_id,
        name=payload.name,
        key_hash=key_hash,
        key_prefix=key_prefix,
        expires_at=expires_at,
    )
    tenant_db.add(api_key)
    await tenant_db.commit()
    await tenant_db.refresh(api_key)
    return ApiKeyCreateResponse(
        id=api_key.id,
        name=api_key.name,
        key=secret,
        key_prefix=api_key.key_prefix,
        expires_at=api_key.expires_at,
    )


@router.get("", response_model=list[ApiKeyRead])
async def list_api_keys(
    membership: TenantMembership = Depends(get_current_tenant_membership),
    tenant_db: AsyncSession = Depends(get_tenant_aware_db),
) -> list[ApiKeyRead]:
    result = await tenant_db.execute(
        select(ApiKey).where(ApiKey.tenant_id == membership.tenant_id).order_by(ApiKey.created_at.desc())
    )
    rows = result.scalars().all()
    return [
        ApiKeyRead(
            id=row.id,
            name=row.name,
            key_prefix=row.key_prefix,
            created_at=row.created_at,
            last_used_at=row.last_used_at,
            expires_at=row.expires_at,
            revoked=row.revoked,
        )
        for row in rows
    ]


@router.delete("/{api_key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    api_key_id: UUID,
    membership: TenantMembership = Depends(get_current_tenant_membership),
    tenant_db: AsyncSession = Depends(get_tenant_aware_db),
) -> None:
    if membership.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")

    api_key = await tenant_db.get(ApiKey, api_key_id)
    if api_key is None or api_key.tenant_id != membership.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")
    api_key.revoked = True
    await tenant_db.commit()
