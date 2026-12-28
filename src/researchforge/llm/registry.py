"""Configurable LLM provider registry with strict privacy/fallback rules (WP3.10)."""

from __future__ import annotations

from researchforge.llm.contracts import (
    LLMErrorCategory,
    LLMProvider,
    LLMProviderError,
    ProviderHealth,
)


class ProviderRegistry:
    """Manages registered LLM providers without silent external/paid fallbacks."""

    def __init__(self, *, allow_external_inference: bool = False) -> None:
        self._providers: dict[str, LLMProvider] = {}
        self._enabled: dict[str, bool] = {}
        self._default: str | None = None
        self._allow_external = allow_external_inference

    def register(
        self, provider: LLMProvider, *, enabled: bool = True, set_default: bool = False
    ) -> None:
        self._providers[provider.name] = provider
        self._enabled[provider.name] = enabled
        if set_default or self._default is None:
            self._default = provider.name

    def set_enabled(self, name: str, enabled: bool) -> None:
        if name not in self._providers:
            raise LLMProviderError(
                f"Unknown provider: {name}",
                category=LLMErrorCategory.PROVIDER_UNAVAILABLE,
                provider=name,
            )
        self._enabled[name] = enabled

    def get(self, name: str | None = None, *, allow_external: bool | None = None) -> LLMProvider:
        target = name or self._default
        if not target or target not in self._providers:
            raise LLMProviderError(
                f"LLM provider not registered: {target!r}",
                category=LLMErrorCategory.PROVIDER_UNAVAILABLE,
                provider=str(target),
            )
        if not self._enabled.get(target, False):
            raise LLMProviderError(
                f"LLM provider is disabled: {target!r}",
                category=LLMErrorCategory.PROVIDER_UNAVAILABLE,
                provider=target,
            )
        provider = self._providers[target]
        external_ok = self._allow_external if allow_external is None else allow_external
        if not provider.is_local and not provider.is_mock and not external_ok:
            raise LLMProviderError(
                f"External inference blocked by privacy policy for provider '{target}'.",
                category=LLMErrorCategory.DATA_TRANSFER_BLOCKED,
                provider=target,
            )
        return provider

    def select_with_policy(
        self,
        preferred: str,
        *,
        fallback: str | None = None,
        allow_cross_provider_fallback: bool = False,
    ) -> LLMProvider:
        """Select preferred provider; never silently switch to an external/paid fallback."""
        try:
            return self.get(preferred)
        except LLMProviderError:
            if not fallback or not allow_cross_provider_fallback:
                raise
            return self.get(fallback)

    def list_health(self) -> list[ProviderHealth]:
        return [p.health() for p in self._providers.values()]

    def list_names(self) -> list[str]:
        return sorted(self._providers.keys())
