"""Backward-compatible alias for the AI provider implemented in :mod:`chaoxing_ng.tiku`."""

from __future__ import annotations

from .tiku.providers import AIProvider


class DeepSeekProvider(AIProvider):
    """Compatibility name used by the early MVP CLI and tests."""
