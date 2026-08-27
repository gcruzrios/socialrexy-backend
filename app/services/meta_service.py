"""
Meta (Facebook/Instagram) connector -- §6, §6b, §6c, §7, §8 of the spec.

These classes define the isolated integration layer boundary the rest of
the app is written against. Every method is a stub: it validates inputs and
returns a realistic mock shape so routers, tests and the frontend contract
can be built now, without Meta App Review being complete (§6c flags that
review as a slow external dependency that should start early but does not
block this layer's shape).

Wiring a real Meta Graph API client later means implementing these bodies
with `httpx` calls -- no call site elsewhere in the app should need to
change, since they only depend on this interface.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


@dataclass
class MetaPage:
    external_page_id: str
    name: str
    has_linked_instagram: bool
    instagram_account_id: str | None = None


class MetaAuthService:
    async def build_authorize_url(self, state: str, redirect_uri: str) -> str:
        return (
            "https://www.facebook.com/v19.0/dialog/oauth"
            f"?client_id=REPLACE_WITH_META_APP_ID&redirect_uri={redirect_uri}"
            f"&state={state}&scope=pages_show_list,instagram_basic,instagram_content_publish,pages_read_engagement"
        )

    async def exchange_code_for_token(self, code: str) -> dict:
        """TODO: call /oauth/access_token then exchange for a long-lived token."""
        raise NotImplementedError("Meta OAuth exchange requires a configured Meta App (App Review §6c)")


class MetaPageService:
    async def list_pages(self, access_token: str) -> list[MetaPage]:
        raise NotImplementedError("Requires a live Meta access token")


class MetaComplianceService:
    """§6c: webhook signature verification, deauthorization, data deletion."""

    def verify_webhook_signature(self, payload: bytes, signature_header: str | None, app_secret: str) -> bool:
        import hashlib
        import hmac

        if not signature_header or not signature_header.startswith("sha256="):
            return False
        expected = hmac.new(app_secret.encode(), payload, hashlib.sha256).hexdigest()
        provided = signature_header.removeprefix("sha256=")
        return hmac.compare_digest(expected, provided)


class MetaInsightsService:
    async def fetch_account_insights(self, external_account_id: str, access_token: str) -> dict:
        raise NotImplementedError


class TokenHealthWorker:
    """§6b: daily scan for connections expiring within 7 days."""

    EXPIRY_WARNING_WINDOW = timedelta(days=7)

    def needs_attention(self, token_expires_at: datetime | None) -> bool:
        if token_expires_at is None:
            return False
        return token_expires_at < datetime.now(timezone.utc) + self.EXPIRY_WARNING_WINDOW


def generate_confirmation_code() -> str:
    return uuid.uuid4().hex
