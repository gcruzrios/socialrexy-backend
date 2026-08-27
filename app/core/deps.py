import uuid
from dataclasses import dataclass

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db, set_tenant_context, set_user_context
from app.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from app.core.security import InvalidTokenError, TokenType, decode_token
from app.models.organization import Organization, OrganizationMember, Role
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None:
        raise UnauthorizedError("Missing bearer token")

    try:
        payload = decode_token(credentials.credentials, TokenType.ACCESS)
    except InvalidTokenError as exc:
        raise UnauthorizedError(str(exc)) from exc

    user_id = payload.get("sub")
    if not user_id:
        raise UnauthorizedError("Malformed token")

    await set_user_context(db, user_id)

    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise UnauthorizedError("User not found or inactive")

    return user


@dataclass
class OrgContext:
    organization: Organization
    membership: OrganizationMember
    role: Role


async def get_org_context(
    x_organization_id: str = Header(..., alias="X-Organization-Id"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrgContext:
    """
    Resolves and enforces the tenant boundary for the request. Every route
    that touches tenant-scoped data must depend on this (directly or via
    `require_permission`) so that:
      1. the app-layer query is filtered by organization_id, and
      2. the Postgres RLS session variable is set for defense in depth (§4).
    """
    try:
        org_id = uuid.UUID(x_organization_id)
    except ValueError as exc:
        raise ForbiddenError("Invalid X-Organization-Id header") from exc

    await set_tenant_context(db, str(org_id))

    result = await db.execute(
        select(OrganizationMember, Organization, Role)
        .join(Organization, Organization.id == OrganizationMember.organization_id)
        .join(Role, Role.id == OrganizationMember.role_id)
        .where(
            OrganizationMember.organization_id == org_id,
            OrganizationMember.user_id == current_user.id,
            OrganizationMember.status == "active",
        )
    )
    row = result.first()
    if row is None:
        raise NotFoundError("Organization")

    membership, organization, role = row
    return OrgContext(organization=organization, membership=membership, role=role)


async def get_current_superuser(current_user: User = Depends(get_current_user)) -> User:
    """
    §18: `/api/v1/admin` is internal-ops-only with a separate auth scope.
    Deliberately checks `is_superuser` rather than any organization's role --
    admin endpoints operate across tenants and must not be reachable via
    ordinary org membership, however elevated.
    """
    if not current_user.is_superuser:
        raise ForbiddenError("Admin access required")
    return current_user


def require_permission(permission: str):
    async def _check(ctx: OrgContext = Depends(get_org_context)) -> OrgContext:
        grants = ctx.role.permissions.get("grants", [])
        if permission not in grants:
            raise ForbiddenError(f"Role '{ctx.role.name}' lacks permission '{permission}'")
        return ctx

    return _check
