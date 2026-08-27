from pydantic import BaseModel


class UserUpdate(BaseModel):
    full_name: str | None = None


class UserDataExport(BaseModel):
    """§20b: `GET /api/v1/users/me/export` -- data portability."""

    user: dict
    organization_memberships: list[dict]
