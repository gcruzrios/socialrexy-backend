"""row level security policies

Revision ID: dbf75d8ad92d
Revises: 2415ffbaa7b0
Create Date: 2026-08-27 08:30:52.389593

Implements §4 of the spec: application-layer tenant filtering is necessary
but not sufficient, so every tenant-scoped table also gets a Postgres RLS
policy keyed off two session variables that the API sets per request
(app/core/db.py):

  - app.current_org_id  -> normal tenant-scoped access
  - app.current_user_id -> lets a user see their own organization_members
                            rows before an org context has been selected
                            (needed for "list my organizations")

The API connects as a dedicated, non-superuser `rexy_app` role (created
here) rather than the `postgres` admin role Alembic itself uses -- RLS is
silently bypassed for superusers and table owners, so enforcing it for real
requires running the app as an unprivileged role that only has DML grants.
"""
from typing import Sequence, Union

from alembic import op

from app.core.config import get_settings

revision: str = 'dbf75d8ad92d'
down_revision: Union[str, None] = '2415ffbaa7b0'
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

# Not simple organization_id-only tables the app role still needs DML on.
NON_TENANT_TABLES_FOR_APP_ROLE = [
    "organizations",
    "users",
    "roles",
    "organization_members",
    "oauth_states",
    "webhook_events",
    "data_deletion_requests",
]


def _sql_literal(value: str) -> str:
    """Escapes a value for embedding as a single-quoted SQL literal.

    These migrations only ever embed values sourced from server-side
    settings (.env), never end-user input, so string formatting here is
    safe -- this just guards against a stray quote in a generated secret.
    """
    return value.replace("'", "''")


def upgrade() -> None:
    settings = get_settings()
    app_role = settings.app_db_user
    app_password = _sql_literal(settings.app_db_password)

    # Role/password/database-grant management is intercepted by managed
    # Postgres control planes (Neon included) outside normal MVCC. Batched
    # into the same multi-statement transaction as the rest of this
    # migration, the role can silently vanish once that transaction commits
    # even though no error is raised -- autocommit_block runs these as
    # standalone, immediately-committed statements instead.
    with op.get_context().autocommit_block():
        # DO blocks cannot take bind parameters, so the role name/password
        # are embedded directly (see _sql_literal above for why that's
        # acceptable).
        op.execute(
            f"DO $$ BEGIN "
            f"IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = '{app_role}') THEN "
            f"CREATE ROLE \"{app_role}\" LOGIN PASSWORD '{app_password}'; "
            f"END IF; END $$;"
        )
        op.execute(f"ALTER ROLE \"{app_role}\" PASSWORD '{app_password}'")
        op.execute(f'GRANT CONNECT ON DATABASE "{settings.postgres_db}" TO "{app_role}"')

    op.execute(f'GRANT USAGE ON SCHEMA public TO "{app_role}"')

    for table in TENANT_TABLES + NON_TENANT_TABLES_FOR_APP_ROLE:
        op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON public."{table}" TO "{app_role}"')

    for table in TENANT_TABLES:
        op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(
            f'CREATE POLICY tenant_isolation ON public."{table}" '
            f"USING (organization_id = current_setting('app.current_org_id', true)::uuid) "
            f"WITH CHECK (organization_id = current_setting('app.current_org_id', true)::uuid)"
        )

    # organization_members needs a wider policy: a user must be able to see
    # their own membership rows (across all orgs) before any org context is
    # selected, in addition to the normal org-scoped view once one is.
    op.execute('ALTER TABLE public.organization_members ENABLE ROW LEVEL SECURITY')
    op.execute(
        "CREATE POLICY tenant_or_self_isolation ON public.organization_members "
        "USING ("
        "  organization_id = current_setting('app.current_org_id', true)::uuid"
        "  OR user_id = current_setting('app.current_user_id', true)::uuid"
        ") "
        "WITH CHECK (organization_id = current_setting('app.current_org_id', true)::uuid)"
    )


def downgrade() -> None:
    settings = get_settings()
    app_role = settings.app_db_user

    op.execute('DROP POLICY IF EXISTS tenant_or_self_isolation ON public.organization_members')
    op.execute('ALTER TABLE public.organization_members DISABLE ROW LEVEL SECURITY')

    for table in TENANT_TABLES:
        op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON public."{table}"')
        op.execute(f'ALTER TABLE public."{table}" DISABLE ROW LEVEL SECURITY')

    for table in TENANT_TABLES + NON_TENANT_TABLES_FOR_APP_ROLE:
        op.execute(f'REVOKE SELECT, INSERT, UPDATE, DELETE ON public."{table}" FROM "{app_role}"')

    op.execute(f'REVOKE USAGE ON SCHEMA public FROM "{app_role}"')

    with op.get_context().autocommit_block():
        op.execute(f'REVOKE CONNECT ON DATABASE "{settings.postgres_db}" FROM "{app_role}"')
        op.execute(f'DROP ROLE IF EXISTS "{app_role}"')
