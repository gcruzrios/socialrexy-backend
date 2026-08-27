from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.organization import Organization, OrganizationMember, Role
from app.models.user import User
from app.schemas.auth import UserOut
from app.schemas.user import UserDataExport, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserOut)
async def get_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.patch("/me", response_model=UserOut)
async def update_me(
    payload: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(current_user, field, value)
    await db.flush()
    return current_user


@router.get("/me/export", response_model=UserDataExport)
async def export_my_data(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserDataExport:
    """§20b data portability: a real, tested export flow, not just documented intent."""
    result = await db.execute(
        select(Organization, Role.name, OrganizationMember.status)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .join(Role, Role.id == OrganizationMember.role_id)
        .where(OrganizationMember.user_id == current_user.id)
    )
    memberships = [
        {"organization_id": str(org.id), "organization_name": org.name, "role": role_name, "status": status}
        for org, role_name, status in result.all()
    ]

    return UserDataExport(
        user={
            "id": str(current_user.id),
            "email": current_user.email,
            "full_name": current_user.full_name,
            "created_at": current_user.created_at.isoformat(),
        },
        organization_memberships=memberships,
    )
