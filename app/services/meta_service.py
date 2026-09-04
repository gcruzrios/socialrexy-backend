"""
Meta (Facebook/Instagram) connector -- §6, §6b, §6c, §7, §8 of the spec.

This is the isolated integration-layer boundary the rest of the app is
written against: routers and workers depend only on the class interfaces
here, never on `httpx` or Graph API URLs directly.

Wired flows:
  - `MetaAuthService.build_authorize_url` / `exchange_code_for_token`
    (§6): Facebook Login OAuth -- code -> short-lived user token ->
    long-lived user token, plus /me and /me/permissions lookups.
  - `MetaPageService.list_pages` (§7): GET /me/accounts, following cursor
    pagination, returning one entry per Page the user administers with
    that Page's own access token.

Still stubbed (need the publish worker / App Review-gated insights):
  - `MetaInsightsService.fetch_account_insights`
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings

settings = get_settings()

_HTTP_TIMEOUT = 15.0


class MetaNotConfiguredError(Exception):
    """META_APP_ID / META_APP_SECRET are not set. Routers map this to 501."""


class MetaAPIError(Exception):
    """The Meta Graph API returned a non-200 response. Routers map this to 502."""

    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"Meta Graph API error {status_code}: {detail}")


@dataclass
class MetaTokenBundle:
    access_token: str
    token_type: str
    expires_at: datetime | None
    external_user_id: str
    external_user_name: str | None
    scopes: list[str]


@dataclass
class MetaPage:
    external_page_id: str
    name: str
    access_token: str
    category: str | None = None
    tasks: list[str] = field(default_factory=list)
    picture_url: str | None = None
    has_linked_instagram: bool = False
    instagram_account_id: str | None = None
    instagram_username: str | None = None


def _graph_url(path: str) -> str:
    return f"{settings.meta_graph_base_url}/{settings.meta_api_version}/{path.lstrip('/')}"


async def _get_json(client: httpx.AsyncClient, url: str, params: dict) -> dict:
    """GET `url`, raising MetaAPIError on any non-200 with Meta's error text."""
    response = await client.get(url, params=params or None)
    if response.status_code != 200:
        detail = response.text
        try:
            error = response.json().get("error", {})
            detail = error.get("message") or detail
        except ValueError:
            pass
        raise MetaAPIError(response.status_code, detail)
    return response.json()


class MetaAuthService:
    def __init__(self) -> None:
        self._app_id = settings.meta_app_id
        self._app_secret = settings.meta_app_secret
        raw_scopes = settings.meta_oauth_scopes.replace(" ", ",")
        self._scopes = [s.strip() for s in raw_scopes.split(",") if s.strip()]

    def _require_config(self) -> None:
        if not self._app_id or not self._app_secret:
            raise MetaNotConfiguredError(
                "META_APP_ID / META_APP_SECRET are not set; configure the Meta app "
                "before connecting Facebook accounts"
            )

    async def build_authorize_url(self, state: str, redirect_uri: str) -> str:
        """The URL the browser is sent to, to begin Facebook Login."""
        self._require_config()
        query = urlencode(
            {
                "client_id": self._app_id,
                "redirect_uri": redirect_uri,
                "state": state,
                "response_type": "code",
                "scope": ",".join(self._scopes),
            }
        )
        return f"https://www.facebook.com/{settings.meta_api_version}/dialog/oauth?{query}"

    async def exchange_code_for_token(self, code: str, redirect_uri: str) -> MetaTokenBundle:
        """
        code -> short-lived user token -> long-lived user token (~60 days),
        then resolve the Facebook user id/name and the scopes actually
        granted. `redirect_uri` must byte-for-byte match the one used in
        `build_authorize_url` or Meta rejects the exchange.
        """
        self._require_config()
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
            short = await _get_json(
                client,
                _graph_url("oauth/access_token"),
                {
                    "client_id": self._app_id,
                    "client_secret": self._app_secret,
                    "redirect_uri": redirect_uri,
                    "code": code,
                },
            )
            short_token = short["access_token"]

            long = await _get_json(
                client,
                _graph_url("oauth/access_token"),
                {
                    "grant_type": "fb_exchange_token",
                    "client_id": self._app_id,
                    "client_secret": self._app_secret,
                    "fb_exchange_token": short_token,
                },
            )
            long_token = long["access_token"]
            expires_in = long.get("expires_in")  # omitted => no/unknown expiry
            expires_at = (
                datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))
                if expires_in
                else None
            )

            me = await _get_json(
                client, _graph_url("me"), {"fields": "id,name", "access_token": long_token}
            )
            perms = await _get_json(
                client, _graph_url("me/permissions"), {"access_token": long_token}
            )
            granted = [
                row["permission"]
                for row in perms.get("data", [])
                if row.get("status") == "granted"
            ]

        return MetaTokenBundle(
            access_token=long_token,
            token_type=long.get("token_type", "bearer"),
            expires_at=expires_at,
            external_user_id=str(me["id"]),
            external_user_name=me.get("name"),
            scopes=granted or self._scopes,
        )


class MetaPageService:
    _FIELDS = (
        "id,name,access_token,category,tasks,"
        "picture{url},instagram_business_account{id,username}"
    )

    async def list_pages(self, user_access_token: str) -> list[MetaPage]:
        """Every Page the user administers, with that Page's own token."""
        pages: list[MetaPage] = []
        url = _graph_url("me/accounts")
        params: dict = {
            "fields": self._FIELDS,
            "access_token": user_access_token,
            "limit": 100,
        }
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
            while url:
                data = await _get_json(client, url, params)
                for item in data.get("data", []):
                    instagram = item.get("instagram_business_account") or {}
                    picture = (item.get("picture") or {}).get("data") or {}
                    pages.append(
                        MetaPage(
                            external_page_id=str(item["id"]),
                            name=item.get("name", ""),
                            access_token=item.get("access_token", ""),
                            category=item.get("category"),
                            tasks=list(item.get("tasks") or []),
                            picture_url=picture.get("url"),
                            has_linked_instagram=bool(instagram),
                            instagram_account_id=instagram.get("id"),
                            instagram_username=instagram.get("username"),
                        )
                    )
                # `paging.next` is a fully-formed URL with its own querystring.
                url = (data.get("paging") or {}).get("next", "")
                params = {}
        return pages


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
