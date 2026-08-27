from typing import Any, Protocol


class AIProvider(Protocol):
    """
    §16 of the spec: never hard-code a single model. Real providers
    (OpenAIProvider, AnthropicProvider, GeminiProvider) implement this same
    interface; swapping providers or A/B testing prompt versions never
    touches call sites, only app/services/ai_provider_factory.py.
    """

    name: str

    async def generate_text(self, prompt: str, **kwargs: Any) -> str: ...

    async def generate_structured(self, prompt: str, schema_hint: str, **kwargs: Any) -> dict: ...

    async def analyze_image(self, image_url: str, prompt: str, **kwargs: Any) -> dict: ...


class MockAIProvider:
    """
    Deterministic, zero-cost stand-in used until real provider credentials
    are wired in. Produces well-formed content per §10 so the rest of the
    pipeline (safety layer, approval, scheduling) can be built and tested
    against it today.
    """

    name = "mock"
    model_name = "mock-social-copywriter-v1"

    async def generate_text(self, prompt: str, **kwargs: Any) -> str:
        return f"[mock generation for prompt: {prompt[:80]}]"

    async def generate_structured(self, prompt: str, schema_hint: str, **kwargs: Any) -> dict:
        business = kwargs.get("business", "your business")
        promotion = kwargs.get("promotion")
        audience = kwargs.get("audience", "your audience")
        hook = f"Descubre por qué {audience} elige {business}"
        caption = (
            f"{hook}. "
            + (f"Aprovecha: {promotion}. " if promotion else "")
            + "Reserva hoy y vive la experiencia."
        )
        return {
            "hook": hook,
            "caption": caption,
            "cta": "Reserva ahora",
            "hashtags": ["#CostaRica", "#" + "".join(ch for ch in business if ch.isalnum())][:5],
            "visual_brief": f"Foto/video mostrando {business} en su mejor momento del día.",
            "reel_script": f"Escena 1: exterior de {business}. Escena 2: detalle de la experiencia. Escena 3: CTA.",
            "story_sequence": [
                "Slide 1: pregunta enganchadora",
                "Slide 2: propuesta de valor",
                "Slide 3: CTA con swipe-up/link",
            ],
        }

    async def analyze_image(self, image_url: str, prompt: str, **kwargs: Any) -> dict:
        return {"labels": [], "note": "mock provider does not perform real image analysis"}
