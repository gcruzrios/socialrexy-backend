from fastapi import APIRouter

from app.api.v1 import (
    admin,
    ai,
    analytics,
    auth,
    billing,
    calendar,
    campaigns,
    clients,
    content,
    media,
    meta,
    organizations,
    publications,
    social,
    usage,
    users,
    webhooks,
    wordpress,
)

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(organizations.router)
api_router.include_router(clients.router)
api_router.include_router(campaigns.router)
api_router.include_router(content.router)
api_router.include_router(media.router)
api_router.include_router(calendar.router)
api_router.include_router(social.router)
api_router.include_router(meta.router)
api_router.include_router(wordpress.router)
api_router.include_router(publications.router)
api_router.include_router(analytics.router)
api_router.include_router(ai.router)
api_router.include_router(billing.router)
api_router.include_router(usage.router)
api_router.include_router(webhooks.router)
api_router.include_router(admin.router)
