"""seed system roles

Revision ID: 567a29481c73
Revises: dbf75d8ad92d
Create Date: 2026-08-27 08:32:49.887272

Seeds the five system roles from §4 of the spec (OWNER, ADMIN, EDITOR,
APPROVER, VIEWER) with a coarse permission matrix used by
app/core/deps.py::require_permission. Organizations cannot function without
at least these roles present, so this ships as a migration rather than an
app-level seed script.
"""
import uuid
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.sql import table, column

revision: str = '567a29481c73'
down_revision: Union[str, None] = 'dbf75d8ad92d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

roles_table = table(
    "roles",
    column("id", postgresql.UUID(as_uuid=True)),
    column("name", sa.String),
    column("description", sa.String),
    column("permissions", postgresql.JSONB),
    column("is_system", sa.Boolean),
)

ALL_PERMISSIONS = [
    "organization.manage",
    "members.manage",
    "billing.manage",
    "clients.manage",
    "brand_profiles.manage",
    "content.create",
    "content.edit",
    "content.approve",
    "content.schedule",
    "media.manage",
    "social_connections.manage",
    "wordpress_sites.manage",
    "analytics.view",
]

ROLE_DEFINITIONS = {
    "OWNER": {
        "description": "Full control, including billing and organization settings.",
        "permissions": ALL_PERMISSIONS,
    },
    "ADMIN": {
        "description": "Full operational control except deleting the organization.",
        "permissions": [p for p in ALL_PERMISSIONS if p != "organization.manage"],
    },
    "EDITOR": {
        "description": "Creates and edits content and media, cannot approve or publish.",
        "permissions": [
            "clients.manage",
            "brand_profiles.manage",
            "content.create",
            "content.edit",
            "media.manage",
            "analytics.view",
        ],
    },
    "APPROVER": {
        "description": "Reviews and approves/schedules content, does not create it.",
        "permissions": ["content.approve", "content.schedule", "analytics.view"],
    },
    "VIEWER": {
        "description": "Read-only access to content, calendar and analytics.",
        "permissions": ["analytics.view"],
    },
}


def upgrade() -> None:
    op.bulk_insert(
        roles_table,
        [
            {
                "id": uuid.uuid4(),
                "name": name,
                "description": definition["description"],
                "permissions": {"grants": definition["permissions"]},
                "is_system": True,
            }
            for name, definition in ROLE_DEFINITIONS.items()
        ],
    )


def downgrade() -> None:
    op.execute("DELETE FROM roles WHERE is_system = true AND name IN ('OWNER','ADMIN','EDITOR','APPROVER','VIEWER')")
