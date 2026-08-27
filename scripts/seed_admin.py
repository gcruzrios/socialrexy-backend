"""
Seeds the initial admin user + organization for local development.

Usage:
    ./.venv/bin/python -m scripts.seed_admin

Idempotent: safe to re-run, it no-ops if SEED_ADMIN_EMAIL already exists.
"""

import asyncio

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import AsyncSessionLocal, set_tenant_context, set_user_context
from app.core.security import hash_password
from app.models.billing import Subscription
from app.models.enums import PlanTier, SubscriptionStatus
from app.models.organization import Organization, OrganizationMember, Role
from app.models.user import User
from app.services.slug import slugify, unique_org_slug

settings = get_settings()


async def seed() -> None:
    async with AsyncSessionLocal() as db:
        existing = (await db.execute(select(User).where(User.email == settings.seed_admin_email.lower()))).scalar_one_or_none()
        if existing is not None:
            print(f"Admin user '{settings.seed_admin_email}' already exists (id={existing.id}); nothing to do.")
            return

        user = User(
            email=settings.seed_admin_email.lower(),
            hashed_password=hash_password(settings.seed_admin_password),
            full_name="BeMANTIS Admin",
            is_active=True,
            is_superuser=True,
        )
        db.add(user)
        await db.flush()

        org = Organization(
            name=settings.seed_admin_org_name,
            slug=await unique_org_slug(db, slugify(settings.seed_admin_org_name)),
        )
        db.add(org)
        await db.flush()

        await set_tenant_context(db, str(org.id))
        await set_user_context(db, str(user.id))

        owner_role = (await db.execute(select(Role).where(Role.name == "OWNER"))).scalar_one()
        db.add(OrganizationMember(organization_id=org.id, user_id=user.id, role_id=owner_role.id, status="active"))
        db.add(Subscription(organization_id=org.id, plan=PlanTier.AGENCY, status=SubscriptionStatus.ACTIVE))

        await db.commit()

        print(f"Created admin user '{user.email}' (id={user.id}) in organization '{org.name}' (id={org.id}).")
        print(f"Login with: {settings.seed_admin_email} / <the password set in .env SEED_ADMIN_PASSWORD>")


if __name__ == "__main__":
    asyncio.run(seed())
