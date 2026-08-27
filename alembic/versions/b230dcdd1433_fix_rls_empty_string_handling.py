"""fix rls empty string handling

Revision ID: b230dcdd1433
Revises: 567a29481c73
Create Date: 2026-08-27 08:46:57.688345

Postgres custom GUCs (the `app.*` session variables the RLS policies read)
are placeholder variables: once `set_config('app.current_org_id', ..., true)`
(SET LOCAL semantics) is called once in a session, the value reverts to an
empty string '' -- not NULL -- once that transaction ends, on every
subsequent transaction over the same pooled connection. `''::uuid` raises
InvalidTextRepresentationError, which took down every RLS-protected query
issued from a connection that had previously served a tenant-scoped request
(discovered via `/organizations/mine`, which never sets app.current_org_id
itself, immediately after a request that did).

Fix: wrap every current_setting() call in NULLIF(..., '') so an empty
string is treated the same as "unset" (NULL), matching what the policies
already assumed.
"""
from typing import Sequence, Union

from alembic import op

revision: str = 'b230dcdd1433'
down_revision: Union[str, None] = '567a29481c73'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_TABLES = [
    "clients",
    "brand_profiles",
    "content_pillars",
    "campaigns",
    "content_items",
    "content_variants",
    "media_assets",
    "social_connections",
    "social_accounts",
    "wordpress_sites",
    "publication_jobs",
    "publication_results",
    "analytics_snapshots",
    "approvals",
    "audit_logs",
    "notifications",
    "subscriptions",
    "usage_counters",
]

CURRENT_ORG_EXPR = "NULLIF(current_setting('app.current_org_id', true), '')::uuid"
CURRENT_USER_EXPR = "NULLIF(current_setting('app.current_user_id', true), '')::uuid"


def upgrade() -> None:
    for table in TENANT_TABLES:
        op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON public."{table}"')
        op.execute(
            f'CREATE POLICY tenant_isolation ON public."{table}" '
            f"USING (organization_id = {CURRENT_ORG_EXPR}) "
            f"WITH CHECK (organization_id = {CURRENT_ORG_EXPR})"
        )

    op.execute('DROP POLICY IF EXISTS tenant_or_self_isolation ON public.organization_members')
    op.execute(
        "CREATE POLICY tenant_or_self_isolation ON public.organization_members "
        f"USING (organization_id = {CURRENT_ORG_EXPR} OR user_id = {CURRENT_USER_EXPR}) "
        f"WITH CHECK (organization_id = {CURRENT_ORG_EXPR})"
    )


def downgrade() -> None:
    old_org_expr = "current_setting('app.current_org_id', true)::uuid"
    old_user_expr = "current_setting('app.current_user_id', true)::uuid"

    for table in TENANT_TABLES:
        op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON public."{table}"')
        op.execute(
            f'CREATE POLICY tenant_isolation ON public."{table}" '
            f"USING (organization_id = {old_org_expr}) "
            f"WITH CHECK (organization_id = {old_org_expr})"
        )

    op.execute('DROP POLICY IF EXISTS tenant_or_self_isolation ON public.organization_members')
    op.execute(
        "CREATE POLICY tenant_or_self_isolation ON public.organization_members "
        f"USING (organization_id = {old_org_expr} OR user_id = {old_user_expr}) "
        f"WITH CHECK (organization_id = {old_org_expr})"
    )
