"""
Unit coverage for the Meta connect flow's integration layer
(app/services/meta_service.py). Pure/mocked -- no Postgres, no network.
"""

import pytest

from app.services import meta_service


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setattr(meta_service.settings, "meta_app_id", "946726387744904")
    monkeypatch.setattr(meta_service.settings, "meta_app_secret", "app-secret")
    monkeypatch.setattr(meta_service.settings, "meta_api_version", "v19.0")
    monkeypatch.setattr(meta_service.settings, "meta_graph_base_url", "https://graph.facebook.com")
    monkeypatch.setattr(
        meta_service.settings,
        "meta_oauth_scopes",
        "pages_show_list,pages_read_engagement,pages_manage_posts,business_management",
    )


async def test_build_authorize_url(configured):
    url = await meta_service.MetaAuthService().build_authorize_url(
        "st4te-token", "https://api.example.com/api/v1/meta/callback"
    )
    assert url.startswith("https://www.facebook.com/v19.0/dialog/oauth?")
    assert "client_id=946726387744904" in url
    assert "state=st4te-token" in url
    assert "redirect_uri=https%3A%2F%2Fapi.example.com%2Fapi%2Fv1%2Fmeta%2Fcallback" in url
    assert "pages_show_list" in url and "pages_manage_posts" in url


async def test_build_authorize_url_requires_config(monkeypatch):
    monkeypatch.setattr(meta_service.settings, "meta_app_id", "")
    monkeypatch.setattr(meta_service.settings, "meta_app_secret", "")
    with pytest.raises(meta_service.MetaNotConfiguredError):
        await meta_service.MetaAuthService().build_authorize_url("s", "https://x/cb")


async def test_exchange_code_for_token(configured, monkeypatch):
    responses = iter(
        [
            {"access_token": "short-lived", "token_type": "bearer"},
            {"access_token": "long-lived", "token_type": "bearer", "expires_in": 5184000},
            {"id": "10000000000001", "name": "Cliente Uno"},
            {
                "data": [
                    {"permission": "pages_show_list", "status": "granted"},
                    {"permission": "pages_manage_posts", "status": "granted"},
                    {"permission": "email", "status": "declined"},
                ]
            },
        ]
    )

    async def fake_get_json(client, url, params):
        return next(responses)

    monkeypatch.setattr(meta_service, "_get_json", fake_get_json)

    bundle = await meta_service.MetaAuthService().exchange_code_for_token(
        "auth-code", "https://api.example.com/api/v1/meta/callback"
    )
    assert bundle.access_token == "long-lived"
    assert bundle.external_user_id == "10000000000001"
    assert bundle.external_user_name == "Cliente Uno"
    assert bundle.expires_at is not None
    assert bundle.scopes == ["pages_show_list", "pages_manage_posts"]


async def test_list_pages_parses_and_follows_pagination(monkeypatch):
    pages_payload = iter(
        [
            {
                "data": [
                    {
                        "id": "111",
                        "name": "Panadería La Espiga",
                        "access_token": "page-token-1",
                        "category": "Bakery",
                        "tasks": ["MANAGE", "CREATE_CONTENT"],
                        "picture": {"data": {"url": "https://cdn/1.jpg"}},
                        "instagram_business_account": {"id": "ig-1", "username": "laespiga"},
                    }
                ],
                "paging": {"next": "https://graph.facebook.com/v19.0/me/accounts?after=CURSOR"},
            },
            {
                "data": [
                    {
                        "id": "222",
                        "name": "Ferretería El Tornillo",
                        "access_token": "page-token-2",
                        "category": "Hardware Store",
                        "tasks": [],
                    }
                ]
            },
        ]
    )

    async def fake_get_json(client, url, params):
        return next(pages_payload)

    monkeypatch.setattr(meta_service, "_get_json", fake_get_json)

    pages = await meta_service.MetaPageService().list_pages("user-token")
    assert [p.external_page_id for p in pages] == ["111", "222"]
    assert pages[0].access_token == "page-token-1"
    assert pages[0].has_linked_instagram is True
    assert pages[0].instagram_account_id == "ig-1"
    assert pages[0].picture_url == "https://cdn/1.jpg"
    assert pages[1].has_linked_instagram is False
    assert pages[1].instagram_account_id is None


async def test_get_json_raises_meta_api_error(monkeypatch):
    class FakeResponse:
        status_code = 400

        def json(self):
            return {"error": {"message": "Invalid OAuth access token.", "code": 190}}

        text = '{"error": {"message": "Invalid OAuth access token."}}'

    class FakeClient:
        async def get(self, url, params=None):
            return FakeResponse()

    with pytest.raises(meta_service.MetaAPIError) as excinfo:
        await meta_service._get_json(FakeClient(), "https://graph.facebook.com/v19.0/me", {})
    assert excinfo.value.status_code == 400
    assert "Invalid OAuth access token." in excinfo.value.detail
