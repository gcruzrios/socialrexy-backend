from fastapi import APIRouter, Depends

from app.core.deps import OrgContext, require_permission
from app.services.ai_provider import MockAIProvider

router = APIRouter(prefix="/ai", tags=["ai"])

_AI_PROVIDER = MockAIProvider()


@router.get("/providers")
async def list_providers(ctx: OrgContext = Depends(require_permission("content.create"))) -> list[dict]:
    """
    §16: providers are swappable behind the AIProvider protocol. Only the
    mock provider is wired today -- OpenAI/Anthropic/Gemini implementations
    slot in without changing any call site.
    """
    return [{"name": _AI_PROVIDER.name, "model": _AI_PROVIDER.model_name, "active": True}]
