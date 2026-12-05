"""Provider registry for model-agnostic AI integration."""

from __future__ import annotations

from backend.cache_store import CacheStore
from backend.config import Settings, get_settings
from backend.providers.base import AIProvider, ProviderError, ProviderHealth
from backend.schemas import ProviderId


def get_provider(
    provider_id: ProviderId | None = None,
    *,
    settings: Settings | None = None,
    cache_store: CacheStore | None = None,
) -> AIProvider:
    """Instantiate the requested AIProvider (or currently configured default)."""
    cfg = settings or get_settings()
    store = cache_store or CacheStore(cfg)
    selected = provider_id or cfg.ai_provider

    if selected == "gemini":
        from backend.providers.gemini_provider import GeminiProvider

        return GeminiProvider(settings=cfg, cache_store=store)
    if selected == "ollama":
        from backend.providers.ollama_provider import OllamaProvider

        return OllamaProvider(settings=cfg, cache_store=store)
    if selected == "offline_template":
        from backend.providers.template_provider import TemplateProvider

        return TemplateProvider(settings=cfg, cache_store=store)

    raise ProviderError(str(selected), f"Unsupported AI provider: {selected}", status_code=400)


__all__ = ["AIProvider", "ProviderError", "ProviderHealth", "get_provider"]
