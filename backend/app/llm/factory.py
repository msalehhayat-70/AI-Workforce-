"""Configuration se gateway banana. Galat ya adhoori configuration par worker shuru hi nahi hota (saaf message ke saath),
taake budget guard kabhi chupke se bekaar na ho (unpriced model = cost 0 = budget kabhi khatam nahi)."""
from collections.abc import Mapping

from app.llm.errors import ProviderNotConfigured
from app.llm.gateway import LLMGateway, UsageStore
from app.llm.pricing import PriceTable
from app.llm.providers.anthropic import AnthropicProvider
from app.llm.providers.base import Provider
from app.llm.providers.fake import FakeProvider
from app.llm.providers.gemini import GeminiProvider
from app.llm.providers.http import HttpPost, default_post

PROVIDERS = ("fake", "gemini", "anthropic")
KEY_VAR = {"gemini": "AIW_GEMINI_API_KEY", "anthropic": "AIW_ANTHROPIC_API_KEY"}


def build_provider(name: str, *, api_key: str | None, timeout: float, post: HttpPost = default_post) -> Provider:
    if name == "fake":
        return FakeProvider()
    if name not in KEY_VAR:
        raise ProviderNotConfigured(f"unknown provider {name!r}; use one of {', '.join(PROVIDERS)} (AIW_LLM_PROVIDER)")
    if not api_key:
        raise ProviderNotConfigured(f"{name} needs an API key: set {KEY_VAR[name]} in backend/.env")
    cls = GeminiProvider if name == "gemini" else AnthropicProvider
    return cls(api_key, timeout=timeout, post=post)


def build_gateway(
    *,
    provider_name: str,
    model: str,
    api_key: str | None,
    prices: Mapping[str, tuple[float, float] | list[float]],
    store: UsageStore,
    timeout: float = 60.0,
    max_attempts: int = 3,
    backoff_base: float = 1.0,
    post: HttpPost = default_post,
) -> LLMGateway:
    model = model or ("fake-1" if provider_name == "fake" else "")
    if not model:
        raise ProviderNotConfigured("set AIW_LLM_MODEL (the model name to use)")
    table = PriceTable(prices)
    if not table.has(model):
        raise ProviderNotConfigured(
            f'no price for model "{model}". Add it in backend/.env, USD per million tokens [input, output], e.g. '
            f'AIW_LLM_PRICES={{"{model}": [0.25, 1.5]}} (take the numbers from the provider\'s pricing page)'
        )
    provider = build_provider(provider_name, api_key=api_key, timeout=timeout, post=post)
    return LLMGateway(provider, store, table, default_model=model, max_attempts=max_attempts, backoff_base=backoff_base)
