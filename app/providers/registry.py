"""Builds the provider set from current settings and defines the fallback order."""

from __future__ import annotations

from dataclasses import dataclass

from app.providers.base import Provider
from app.providers.gemini import GeminiProvider
from app.providers.ollama import OllamaProvider
from app.providers.premium import PremiumProvider
from app.providers.simulated import SimulatedProvider
from app.settings_store import Settings

TIERS = ["simple", "medium", "complex"]

# Each tier's preferred real provider.
PREFERRED = {"simple": "ollama", "medium": "gemini", "complex": "premium"}
REAL_PROVIDERS = ["ollama", "gemini", "premium"]


@dataclass
class ProviderSet:
    real: dict[str, Provider]
    simulated: dict[str, Provider]

    def candidates(self, tier: str) -> list[Provider]:
        """Preferred provider first, then real providers of higher tiers, then lower tiers,
        and finally the simulated stand-in for this tier (always available)."""
        i = TIERS.index(tier)
        order = [TIERS[i], *TIERS[i + 1:], *reversed(TIERS[:i])]
        providers = [self.real[PREFERRED[t]] for t in order if PREFERRED[t] in self.real]
        return [*providers, self.simulated[tier]]

    def get(self, name: str) -> Provider | None:
        if name in self.real:
            return self.real[name]
        if name == "simulated":
            return self.simulated["medium"]
        return None

    def all(self) -> list[Provider]:
        return [self.real[n] for n in REAL_PROVIDERS if n in self.real] + [self.simulated[t] for t in TIERS]


def build_providers(settings: Settings, simulate_sleep: bool = True) -> ProviderSet:
    timeout = settings.request_timeout_s
    return ProviderSet(
        real={
            "ollama": OllamaProvider(settings.ollama_url, settings.ollama_model, timeout),
            "gemini": GeminiProvider(settings.gemini_api_key, settings.gemini_model, timeout),
            "premium": PremiumProvider(
                settings.premium_provider,
                settings.premium_base(),
                settings.premium_model,
                settings.premium_api_key,
                timeout,
            ),
        },
        simulated={t: SimulatedProvider(t, sleep=simulate_sleep) for t in TIERS},
    )
