from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    is_active: bool
    created_at: datetime


class TenantCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=120)


class TenantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    plan: str
    created_at: datetime


class TenantMemberRead(BaseModel):
    membership_id: UUID
    user_id: UUID
    email: EmailStr
    role: str
    joined_at: datetime


class InviteMemberRequest(BaseModel):
    email: EmailStr
    role: str = Field(default="member")


class CheckoutSessionRequest(BaseModel):
    tenant_id: UUID
    success_url: str
    cancel_url: str


class PortalSessionRequest(BaseModel):
    tenant_id: UUID
    return_url: str


class ApiKeyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    expiry_days: Optional[int] = Field(default=30, ge=1, le=365)


class ApiKeyRead(BaseModel):
    id: UUID
    name: str
    key_prefix: str
    created_at: datetime
    last_used_at: Optional[datetime]
    expires_at: Optional[datetime]
    revoked: bool


class ApiKeyCreateResponse(BaseModel):
    id: UUID
    name: str
    key: str
    key_prefix: str
    expires_at: Optional[datetime]
