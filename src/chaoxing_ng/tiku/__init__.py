from __future__ import annotations

from ..config import Config
from ..interaction import Interactor
from .base import FallbackProvider, TikuProvider
from .cache import AnswerCache
from .providers import (
    AIProvider,
    SiliconFlow,
    TikuAdapter,
    TikuGo,
    TikuLike,
    TikuManual,
    TikuYanxi,
)

PROVIDER_REGISTRY: dict[str, type[TikuProvider]] = {
    "TikuYanxi": TikuYanxi,
    "TikuGo": TikuGo,
    "TikuLike": TikuLike,
    "TikuAdapter": TikuAdapter,
    "AI": AIProvider,
    "SiliconFlow": SiliconFlow,
    "TikuManual": TikuManual,
}

__all__ = [
    "AIProvider",
    "AnswerCache",
    "FallbackProvider",
    "PROVIDER_REGISTRY",
    "SiliconFlow",
    "TikuAdapter",
    "TikuGo",
    "TikuLike",
    "TikuManual",
    "TikuProvider",
    "TikuYanxi",
    "build_provider",
]


def build_provider(
    config: Config,
    cache: AnswerCache | None = None,
    interactor: Interactor | None = None,
) -> TikuProvider | None:
    if not config.providers:
        return None
    unknown = [name for name in config.providers if name not in PROVIDER_REGISTRY]
    if unknown:
        raise ValueError(f"未知题库 provider: {', '.join(unknown)}")
    cache = cache or AnswerCache(config.cache_file)
    providers: list[TikuProvider] = []
    for name in config.providers:
        if name == "TikuManual":
            providers.append(TikuManual(config, cache, interactor=interactor))
        else:
            providers.append(PROVIDER_REGISTRY[name](config, cache))
    available = [provider for provider in providers if not provider.disabled]
    if not available:
        return None
    if len(available) == 1:
        return available[0]
    return FallbackProvider(config, available, cache)
