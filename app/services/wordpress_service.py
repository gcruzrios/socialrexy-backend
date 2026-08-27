"""WordPress connector -- §9 of the spec."""

from dataclasses import dataclass

import httpx


@dataclass
class WordPressTestResult:
    ok: bool
    detail: str


class WordPressService:
    async def test_connection(self, site_url: str, username: str, application_password: str) -> WordPressTestResult:
        """
        Validates a connection with a lightweight test call to
        `/wp-json/wp/v2/users/me`, as required by §9's security note.
        """
        url = site_url.rstrip("/") + "/wp-json/wp/v2/users/me"
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(url, auth=(username, application_password))
        except httpx.HTTPError as exc:
            return WordPressTestResult(ok=False, detail=f"Connection failed: {exc}")

        if response.status_code == 200:
            return WordPressTestResult(ok=True, detail="Connected")
        return WordPressTestResult(ok=False, detail=f"WordPress responded {response.status_code}")

    async def create_draft(self, site_url: str, credentials: tuple[str, str], payload: dict) -> dict:
        raise NotImplementedError("Wire real publishing once a WordPress site is connected in production")
