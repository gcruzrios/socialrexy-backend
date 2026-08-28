import secrets
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db, set_tenant_context, set_user_context
from app.core.deps import get_current_user
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import (
    TokenType,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.billing import Subscription
from app.models.enums import PlanTier, SubscriptionStatus
from app.models.oauth import OAuthState
from app.models.organization import Organization, OrganizationMember, Role
from app.models.user import User
from app.services.slug import slugify, unique_org_slug
from app.schemas.auth import (
    ChangePasswordRequest,
    GoogleLoginRequest,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()
_google_request = google_requests.Request()

GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_STATE_TTL_MINUTES = 10


def _google_callback_url() -> str:
    return f"{settings.public_api_base_url.rstrip('/')}/api/v1/auth/google/callback"


async def _get_or_create_google_user(db: AsyncSession, claims: dict, organization_name: str | None = None) -> User:
    google_sub = claims["sub"]
    email = claims["email"].lower()

    result = await db.execute(select(User).where(User.google_sub == google_sub))
    user = result.scalar_one_or_none()
    if user is not None:
        return user

    # No account linked to this Google identity yet -- fall back to matching
    # by email so a user who registered with a password can also sign in
    # with Google, then link the two going forward.
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user is not None:
        user.google_sub = google_sub
        await db.flush()
        return user

    org_name = organization_name or f"{claims.get('name', email.split('@')[0])}'s Organization"
    user = User(
        email=email,
        hashed_password=hash_password(secrets.token_urlsafe(32)),
        full_name=claims.get("name"),
        google_sub=google_sub,
        email_verified_at=datetime.now(timezone.utc) if claims.get("email_verified") else None,
    )
    db.add(user)
    await db.flush()

    org = Organization(name=org_name, slug=await unique_org_slug(db, slugify(org_name)))
    db.add(org)
    await db.flush()

    # New org: tenant context must be set before writing the tenant-scoped
    # organization_members row, or the RLS WITH CHECK clause rejects it.
    await set_tenant_context(db, str(org.id))
    await set_user_context(db, str(user.id))

    owner_role = (await db.execute(select(Role).where(Role.name == "OWNER"))).scalar_one()
    db.add(OrganizationMember(organization_id=org.id, user_id=user.id, role_id=owner_role.id, status="active"))
    db.add(Subscription(organization_id=org.id, plan=PlanTier.FREE, status=SubscriptionStatus.TRIALING))
    await db.flush()
    return user


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    existing = await db.execute(select(User).where(User.email == payload.email.lower()))
    if existing.scalar_one_or_none() is not None:
        raise ConflictError("An account with this email already exists")

    user = User(
        email=payload.email.lower(),
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
    )
    db.add(user)
    await db.flush()

    org = Organization(name=payload.organization_name, slug=await unique_org_slug(db, slugify(payload.organization_name)))
    db.add(org)
    await db.flush()

    # New org: tenant context must be set before writing the tenant-scoped
    # organization_members row, or the RLS WITH CHECK clause rejects it.
    await set_tenant_context(db, str(org.id))
    await set_user_context(db, str(user.id))

    owner_role = (await db.execute(select(Role).where(Role.name == "OWNER"))).scalar_one()
    db.add(OrganizationMember(organization_id=org.id, user_id=user.id, role_id=owner_role.id, status="active"))
    db.add(Subscription(organization_id=org.id, plan=PlanTier.FREE, status=SubscriptionStatus.TRIALING))
    await db.flush()

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    result = await db.execute(select(User).where(User.email == payload.email.lower()))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise UnauthorizedError("Invalid email or password")
    if not user.is_active:
        raise UnauthorizedError("Account is disabled")

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/google", response_model=TokenResponse)
async def google_login(payload: GoogleLoginRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    """ID-token flow: the frontend verifies the user via Google Identity
    Services and posts the resulting credential straight to us."""
    if not settings.google_client_id:
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "Google Sign-In is not configured")

    try:
        claims = google_id_token.verify_oauth2_token(payload.id_token, _google_request, settings.google_client_id)
    except ValueError as exc:
        raise UnauthorizedError("Invalid Google ID token") from exc

    user = await _get_or_create_google_user(db, claims, payload.organization_name)
    if not user.is_active:
        raise UnauthorizedError("Account is disabled")

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.get("/google/authorize")
async def google_authorize(redirect_uri: str, state: str | None = None, db: AsyncSession = Depends(get_db)) -> RedirectResponse:
    """Backend-driven redirect flow, step 1: send the browser to Google's
    consent screen. `redirect_uri` is where WE send the browser back once
    Google auth completes (the frontend's callback page); it must match one
    of our own configured CORS origins so this can't be abused as an open
    redirect for the JWTs we mint in the callback."""
    if not settings.google_client_id:
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "Google Sign-In is not configured")

    origin = urlsplit(redirect_uri)
    if f"{origin.scheme}://{origin.netloc}" not in settings.cors_origins:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "redirect_uri is not an allowed origin")

    final_redirect = redirect_uri
    if state:
        sep = "&" if urlsplit(final_redirect).query else "?"
        final_redirect = f"{final_redirect}{sep}{urlencode({'state': state})}"

    state_token = secrets.token_urlsafe(32)
    db.add(
        OAuthState(
            provider="google_login",
            state_token=state_token,
            redirect_uri=final_redirect,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=GOOGLE_STATE_TTL_MINUTES),
        )
    )
    await db.flush()

    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": _google_callback_url(),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state_token,
        "access_type": "online",
        "prompt": "select_account",
    }
    return RedirectResponse(f"{GOOGLE_AUTHORIZE_URL}?{urlencode(params)}")


@router.get("/google/callback")
async def google_callback(
    db: AsyncSession = Depends(get_db),
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
) -> RedirectResponse:
    """Backend-driven redirect flow, step 2: Google lands the browser here
    with an auth code (or an error), we exchange it for tokens, mint our own
    session, and bounce the browser to the frontend's redirect_uri."""
    oauth_state = None
    if state:
        result = await db.execute(select(OAuthState).where(OAuthState.state_token == state, OAuthState.provider == "google_login"))
        oauth_state = result.scalar_one_or_none()

    if oauth_state is None or oauth_state.consumed_at is not None or oauth_state.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid, expired, or already-used state")

    oauth_state.consumed_at = datetime.now(timezone.utc)
    await db.flush()
    frontend_redirect = oauth_state.redirect_uri or ""

    if error or not code:
        return RedirectResponse(_append_params(frontend_redirect, {"error": error or "missing_code", "error_description": error_description or ""}))

    async with httpx.AsyncClient(timeout=10) as client:
        token_res = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": _google_callback_url(),
                "grant_type": "authorization_code",
            },
        )
    if token_res.status_code != 200 or "id_token" not in token_res.json():
        return RedirectResponse(_append_params(frontend_redirect, {"error": "token_exchange_failed"}))

    try:
        claims = google_id_token.verify_oauth2_token(token_res.json()["id_token"], _google_request, settings.google_client_id)
    except ValueError:
        return RedirectResponse(_append_params(frontend_redirect, {"error": "invalid_id_token"}))

    user = await _get_or_create_google_user(db, claims)
    if not user.is_active:
        return RedirectResponse(_append_params(frontend_redirect, {"error": "account_disabled"}))

    return RedirectResponse(
        _append_params(
            frontend_redirect,
            {"access_token": create_access_token(user.id), "refresh_token": create_refresh_token(user.id)},
        )
    )


def _append_params(url: str, params: dict[str, str]) -> str:
    sep = "&" if urlsplit(url).query else "?"
    return f"{url}{sep}{urlencode(params)}"


@router.post("/refresh", response_model=TokenResponse)
async def refresh(payload: RefreshRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    try:
        claims = decode_token(payload.refresh_token, TokenType.REFRESH)
    except Exception as exc:
        raise UnauthorizedError("Invalid or expired refresh token") from exc

    user_id = uuid.UUID(claims["sub"])
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise UnauthorizedError("User not found or inactive")

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.get("/me", response_model=UserOut)
async def me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.post("/change-password", status_code=204)
async def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise UnauthorizedError("Current password is incorrect")
    current_user.hashed_password = hash_password(payload.new_password)
    await db.flush()
