"""add encrypted_access_token to social_accounts

Revision ID: f1a2b3c4d5e6
Revises: e27835e7ba5c
Create Date: 2026-09-03 00:00:00.000000

Stores the per-Page access token returned by GET /me/accounts, AES-256-GCM
encrypted at rest by app.services.encryption (same treatment as
social_connections.encrypted_access_token). Publishing to a specific
Facebook Page uses that Page's own token rather than the user token.

The DML grants to the restricted `rexy_app` role are table-level
(GRANT ... ON public."social_accounts"), so they already cover the new
column; RLS is unaffected.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "f1a2b3c4d5e6"
down_revision: Union[str, None] = "e27835e7ba5c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "social_accounts",
        sa.Column("encrypted_access_token", sa.String(length=4096), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("social_accounts", "encrypted_access_token")
