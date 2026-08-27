import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db, set_tenant_context
from app.core.deps import OrgContext, get_current_user, require_permission
from app.core.exceptions import NotFoundError
from app.models.billing import Subscription
from app.models.enums import PlanTier, SubscriptionStatus
from app.models.oauth import DataDeletionRequest
from app.models.organization import Organization, OrganizationMember, Role
from app.models.user import User
from app.services.meta_service import generate_confirmation_code
from app.services.slug import slugify, unique_org_slug
from app.schemas.organization import (
    MemberInviteRequest,
    MemberOut,
    MyOrganizationOut,
    OrganizationCreate,
    OrganizationOut,
)

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.get("/mine", response_model=list[MyOrganizationOut])
async def list_my_organizations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MyOrganizationOut]:
    result = await db.execute(
        select(Organization, Role.name)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .join(Role, Role.id == OrganizationMember.role_id)
        .where(OrganizationMember.user_id == current_user.id, OrganizationMember.status == "active")
    )
    return [
        MyOrganizationOut(
            id=org.id,
            name=org.name,
            slug=org.slug,
            timezone=org.timezone,
            is_active=org.is_active,
            created_at=org.created_at,
            role=role_name,
        )
        for org, role_name in result.all()
    ]


@router.post("", response_model=OrganizationOut, status_code=201)
async def create_organization(
    payload: OrganizationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Organization:
    org = Organization(name=payload.name, slug=await unique_org_slug(db, slugify(payload.name)), timezone=payload.timezone)
    db.add(org)
    await db.flush()

    await set_tenant_context(db, str(org.id))

    owner_role = (await db.execute(select(Role).where(Role.name == "OWNER"))).scalar_one()
    db.add(OrganizationMember(organization_id=org.id, user_id=current_user.id, role_id=owner_role.id, status="active"))
    db.add(Subscription(organization_id=org.id, plan=PlanTier.FREE, status=SubscriptionStatus.TRIALING))
    await db.flush()

    return org


@router.get("/members", response_model=list[MemberOut])
async def list_members(
    ctx: OrgContext = Depends(require_permission("members.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[MemberOut]:
    result = await db.execute(
        select(OrganizationMember, User, Role.name)
        .join(User, User.id == OrganizationMember.user_id)
        .join(Role, Role.id == OrganizationMember.role_id)
        .where(OrganizationMember.organization_id == ctx.organization.id)
    )
    return [
        MemberOut(
            id=member.id,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=role_name,
            status=member.status,
        )
        for member, user, role_name in result.all()
    ]


@router.post("/members", response_model=MemberOut, status_code=201)
async def invite_member(
    payload: MemberInviteRequest,
    ctx: OrgContext = Depends(require_permission("members.manage")),
    db: AsyncSession = Depends(get_db),
) -> MemberOut:
    user = (await db.execute(select(User).where(User.email == payload.email.lower()))).scalar_one_or_none()
    if user is None:
        raise NotFoundError("User (they must register an account before being invited)")

    role = (await db.execute(select(Role).where(Role.name == payload.role.upper()))).scalar_one_or_none()
    if role is None:
        raise NotFoundError("Role")

    existing = await db.execute(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == ctx.organization.id,
            OrganizationMember.user_id == user.id,
        )
    )
    member = existing.scalar_one_or_none()
    if member is None:
        member = OrganizationMember(organization_id=ctx.organization.id, user_id=user.id, role_id=role.id, status="active")
        db.add(member)
    else:
        member.role_id = role.id
        member.status = "active"
    await db.flush()

    return MemberOut(id=member.id, user_id=user.id, email=user.email, full_name=user.full_name, role=role.name, status=member.status)


@router.post("/{organization_id}/delete", status_code=202)
async def delete_organization(
    organization_id: uuid.UUID,
    ctx: OrgContext = Depends(require_permission("organization.manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    §20b right to erasure. Deletes CASCADE through every tenant table via
    the organization_id FK (see alembic/versions/2415ffbaa7b0_initial_schema.py),
    which itself satisfies the requirement; a `data_deletion_requests` audit
    row is kept (organization_id set to NULL by the FK's ON DELETE SET NULL)
    so support can prove the erasure happened even after the org is gone.
    """
    if str(ctx.organization.id) != str(organization_id):
        raise NotFoundError("Organization")

    confirmation_code = generate_confirmation_code()
    db.add(
        DataDeletionRequest(
            organization_id=ctx.organization.id,
            initiated_by="user",
            requesting_user_id=ctx.membership.user_id,
            confirmation_code=confirmation_code,
            requested_at=datetime.now(timezone.utc),
            status="processing",
        )
    )
    await db.flush()

    await db.delete(ctx.organization)

    return {"status": "processing", "confirmation_code": confirmation_code}
