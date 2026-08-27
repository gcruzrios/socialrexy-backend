import hashlib
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import OrgContext, require_permission
from app.core.exceptions import ConflictError, NotFoundError
from app.models.client import BrandProfile, Client
from app.models.content import Approval, ContentItem, ContentVariant
from app.models.enums import ContentStatus, PublicationJobStatus
from app.models.publication import PublicationJob
from app.schemas.content import (
    ContentApproveRequest,
    ContentGenerateRequest,
    ContentItemOut,
    ContentItemUpdate,
    ContentScheduleRequest,
    ContentVariantOut,
)
from app.services.ai_provider import MockAIProvider
from app.services.audit import record_audit_log
from app.services.content_safety import run_safety_checks
from app.services.plan_limits import release_ai_tokens, reserve_ai_tokens

router = APIRouter(prefix="/content", tags=["content"])

AI_PROVIDER = MockAIProvider()
ESTIMATED_TOKENS_PER_GENERATION = 800
PROMPT_TEMPLATE_VERSION = "v1"
RECENT_CAPTIONS_FOR_DEDUP = 20


async def _get_content_or_404(db: AsyncSession, ctx: OrgContext, content_id: uuid.UUID) -> ContentItem:
    result = await db.execute(
        select(ContentItem).where(ContentItem.id == content_id, ContentItem.organization_id == ctx.organization.id)
    )
    item = result.scalar_one_or_none()
    if item is None:
        raise NotFoundError("Content item")
    return item


@router.post("/generate", response_model=ContentItemOut, status_code=201)
async def generate_content(
    payload: ContentGenerateRequest,
    ctx: OrgContext = Depends(require_permission("content.create")),
    db: AsyncSession = Depends(get_db),
) -> ContentItem:
    client = (
        await db.execute(select(Client).where(Client.id == payload.client_id, Client.organization_id == ctx.organization.id))
    ).scalar_one_or_none()
    if client is None:
        raise NotFoundError("Client")

    brand_profile = (
        await db.execute(
            select(BrandProfile).where(BrandProfile.client_id == client.id, BrandProfile.organization_id == ctx.organization.id)
        )
    ).scalar_one_or_none()
    prohibited_vocabulary = brand_profile.prohibited_language if brand_profile else []

    # §19b: reserve-then-commit quota BEFORE the generation call executes.
    reservation = await reserve_ai_tokens(db, ctx.organization.id, ESTIMATED_TOKENS_PER_GENERATION)

    try:
        generated = await AI_PROVIDER.generate_structured(
            prompt=json.dumps(payload.model_dump(mode="json")),
            schema_hint="social_content_v1",
            business=payload.business,
            promotion=payload.promotion,
            audience=payload.audience,
        )
    except Exception:
        await release_ai_tokens(db, ctx.organization.id, ESTIMATED_TOKENS_PER_GENERATION)
        raise

    input_tokens = len(json.dumps(payload.model_dump(mode="json"))) // 4
    output_tokens = len(json.dumps(generated)) // 4
    actual_tokens = input_tokens + output_tokens
    delta = actual_tokens - ESTIMATED_TOKENS_PER_GENERATION
    if delta < 0:
        await release_ai_tokens(db, ctx.organization.id, -delta)
    elif delta > 0:
        await reserve_ai_tokens(db, ctx.organization.id, delta)

    recent_captions = (
        (
            await db.execute(
                select(ContentItem.caption)
                .where(ContentItem.organization_id == ctx.organization.id, ContentItem.client_id == client.id, ContentItem.caption.isnot(None))
                .order_by(ContentItem.created_at.desc())
                .limit(RECENT_CAPTIONS_FOR_DEDUP)
            )
        )
        .scalars()
        .all()
    )

    safety = run_safety_checks(
        caption=generated["caption"],
        hook=generated.get("hook"),
        prohibited_vocabulary=prohibited_vocabulary,
        recent_captions=list(recent_captions),
    )

    channel = payload.channels[0] if payload.channels else "instagram"
    fmt = payload.formats[0] if payload.formats else "post"

    content_item = ContentItem(
        organization_id=ctx.organization.id,
        client_id=client.id,
        campaign_id=payload.campaign_id,
        pillar=payload.pillar,
        status=ContentStatus.REVIEW if safety.has_flags else ContentStatus.DRAFT,
        channel=channel,
        format=fmt,
        hook=generated.get("hook"),
        caption=generated.get("caption"),
        cta=generated.get("cta"),
        hashtags=generated.get("hashtags", []),
        visual_brief=generated.get("visual_brief"),
        reel_script=generated.get("reel_script"),
        story_sequence=generated.get("story_sequence", []),
        safety_flags=safety.flags,
        created_by=ctx.membership.user_id,
    )
    db.add(content_item)
    await db.flush()

    brand_profile_hash = None
    if brand_profile is not None:
        brand_profile_hash = hashlib.sha256(
            json.dumps(
                {
                    "tone": brand_profile.tone,
                    "prohibited": brand_profile.prohibited_language,
                    "preferred": brand_profile.preferred_vocabulary,
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()

    db.add(
        ContentVariant(
            organization_id=ctx.organization.id,
            content_item_id=content_item.id,
            ai_provider=AI_PROVIDER.name,
            model_name=AI_PROVIDER.model_name,
            prompt_template="social_content_v1",
            prompt_template_version=PROMPT_TEMPLATE_VERSION,
            brand_profile_hash=brand_profile_hash,
            generated_payload=generated,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
    )

    await record_audit_log(
        db,
        organization_id=ctx.organization.id,
        actor_user_id=ctx.membership.user_id,
        action="content.generated",
        entity_type="content_item",
        entity_id=content_item.id,
        after_state={"status": content_item.status, "safety_flags": safety.flags},
    )

    return content_item


@router.get("", response_model=list[ContentItemOut])
async def list_content(
    client_id: uuid.UUID | None = None,
    status_filter: str | None = None,
    ctx: OrgContext = Depends(require_permission("analytics.view")),
    db: AsyncSession = Depends(get_db),
) -> list[ContentItem]:
    stmt = select(ContentItem).where(ContentItem.organization_id == ctx.organization.id)
    if client_id is not None:
        stmt = stmt.where(ContentItem.client_id == client_id)
    if status_filter is not None:
        stmt = stmt.where(ContentItem.status == status_filter.upper())
    result = await db.execute(stmt.order_by(ContentItem.created_at.desc()))
    return list(result.scalars().all())


@router.get("/{content_id}", response_model=ContentItemOut)
async def get_content(
    content_id: uuid.UUID,
    ctx: OrgContext = Depends(require_permission("analytics.view")),
    db: AsyncSession = Depends(get_db),
) -> ContentItem:
    return await _get_content_or_404(db, ctx, content_id)


@router.get("/{content_id}/variants", response_model=list[ContentVariantOut])
async def list_content_variants(
    content_id: uuid.UUID,
    ctx: OrgContext = Depends(require_permission("analytics.view")),
    db: AsyncSession = Depends(get_db),
) -> list[ContentVariant]:
    await _get_content_or_404(db, ctx, content_id)
    result = await db.execute(
        select(ContentVariant)
        .where(ContentVariant.content_item_id == content_id, ContentVariant.organization_id == ctx.organization.id)
        .order_by(ContentVariant.created_at.desc())
    )
    return list(result.scalars().all())


@router.patch("/{content_id}", response_model=ContentItemOut)
async def update_content(
    content_id: uuid.UUID,
    payload: ContentItemUpdate,
    ctx: OrgContext = Depends(require_permission("content.edit")),
    db: AsyncSession = Depends(get_db),
) -> ContentItem:
    item = await _get_content_or_404(db, ctx, content_id)
    if item.status not in (ContentStatus.DRAFT, ContentStatus.REVIEW):
        raise ConflictError(f"Cannot edit content in status '{item.status}'")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    await db.flush()
    return item


@router.post("/{content_id}/approve", response_model=ContentItemOut)
async def approve_content(
    content_id: uuid.UUID,
    payload: ContentApproveRequest,
    ctx: OrgContext = Depends(require_permission("content.approve")),
    db: AsyncSession = Depends(get_db),
) -> ContentItem:
    item = await _get_content_or_404(db, ctx, content_id)
    if item.status not in (ContentStatus.DRAFT, ContentStatus.REVIEW):
        raise ConflictError(f"Cannot approve content in status '{item.status}'")

    now = datetime.now(timezone.utc)
    item.status = ContentStatus.APPROVED
    item.approved_by = ctx.membership.user_id
    item.approved_at = now
    db.add(
        Approval(
            organization_id=ctx.organization.id,
            content_id=item.id,
            requested_by=item.created_by,
            approver_id=ctx.membership.user_id,
            status="approved",
            comment=payload.comment,
            decided_at=now,
        )
    )
    await db.flush()

    await record_audit_log(
        db,
        organization_id=ctx.organization.id,
        actor_user_id=ctx.membership.user_id,
        action="content.approved",
        entity_type="content_item",
        entity_id=item.id,
    )
    return item


@router.post("/{content_id}/schedule", response_model=ContentItemOut)
async def schedule_content(
    content_id: uuid.UUID,
    payload: ContentScheduleRequest,
    ctx: OrgContext = Depends(require_permission("content.schedule")),
    db: AsyncSession = Depends(get_db),
) -> ContentItem:
    item = await _get_content_or_404(db, ctx, content_id)
    if item.status != ContentStatus.APPROVED:
        raise ConflictError("Only APPROVED content can be scheduled")

    item.status = ContentStatus.SCHEDULED
    item.scheduled_at = payload.scheduled_at
    item.timezone = payload.timezone

    db.add(
        PublicationJob(
            organization_id=ctx.organization.id,
            content_id=item.id,
            social_account_id=payload.social_account_id,
            wordpress_site_id=payload.wordpress_site_id,
            scheduled_at=payload.scheduled_at,
            timezone=payload.timezone,
            status=PublicationJobStatus.PENDING,
        )
    )
    await db.flush()

    await record_audit_log(
        db,
        organization_id=ctx.organization.id,
        actor_user_id=ctx.membership.user_id,
        action="content.scheduled",
        entity_type="content_item",
        entity_id=item.id,
        after_state={"scheduled_at": payload.scheduled_at.isoformat()},
    )
    return item
