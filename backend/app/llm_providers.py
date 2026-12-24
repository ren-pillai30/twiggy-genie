import logging

from app.config import Settings
from app.llm import GeminiClient
from app.llm_groq import GroqClient

logger = logging.getLogger("twiggy.llm")

Provider = GeminiClient | GroqClient


def build_providers(settings: Settings) -> tuple[Provider, ...]:
    providers: list[Provider] = []
    if settings.llm_configured:
        providers.append(GeminiClient(settings))
    if settings.groq_requested:
        if settings.groq_models:
            providers.extend(GroqClient(settings, model) for model in settings.groq_models)
        else:
            logger.warning("groq_disabled", extra={"error_code": "GROQ_MODEL_MISSING"})
    return tuple(providers)
