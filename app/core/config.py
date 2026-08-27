from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "local"

    postgres_user: str = "postgres"
    postgres_password: str = ""
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "rexy"
    # "disable" for local Postgres; "require" for Neon (or any provider that
    # mandates TLS). asyncpg and psycopg spell this driver option
    # differently, so database_url/sync_database_url translate it below
    # rather than embedding a raw query string in .env.
    postgres_sslmode: str = "disable"

    # Non-superuser role the running API connects as, so that Postgres
    # Row-Level Security policies (§4) are actually enforced -- superusers
    # and table owners silently bypass RLS. Alembic still runs DDL as
    # `postgres` (see sync_database_url) since it needs owner privileges.
    app_db_user: str = "rexy_app"
    app_db_password: str = "change-me-app-role-password"

    jwt_secret_key: str = "insecure-dev-secret"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 30

    seed_admin_email: str = "admin@bemantis.com"
    seed_admin_password: str = "Admin1234!"
    seed_admin_org_name: str = "BeMANTIS"

    default_monthly_ai_token_budget: int = 1_000_000

    # Base64-encoded 32-byte key used to AES-256-GCM encrypt provider tokens
    # (Meta access tokens, WordPress application passwords) at rest per §20.
    token_encryption_key: str = ""

    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    # Meta (Facebook/Instagram) app credentials -- empty until App Review
    # (§6c) is underway. Endpoints that need these return 501 until then.
    meta_app_id: str = ""
    meta_app_secret: str = ""

    @property
    def database_url(self) -> str:
        """Runtime connection used by the API -- the restricted `rexy_app` role."""
        url = (
            f"postgresql+asyncpg://{self.app_db_user}:{self.app_db_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )
        if self.postgres_sslmode != "disable":
            url += f"?ssl={self.postgres_sslmode}"
        return url

    @property
    def sync_database_url(self) -> str:
        """Used by Alembic, which runs migrations synchronously."""
        url = (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )
        if self.postgres_sslmode != "disable":
            url += f"?sslmode={self.postgres_sslmode}"
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
